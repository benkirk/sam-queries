"""Authentication blueprint for login/logout functionality."""

import logging
import threading
from urllib.parse import urlencode

from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, current_app, session,
)
from flask_limiter.util import get_remote_address
from sqlalchemy.orm import Session
from flask_login import login_user, logout_user, login_required, current_user
from webapp.auth import impersonation
from webapp.auth.models import AuthUser
from webapp.auth.providers import get_auth_provider, OIDCAuthProvider
from webapp.auth.redirects import is_safe_redirect
from webapp.extensions import db
from webapp.limiter import limiter as _rate_limit


def _ip_key():
    """Per-IP rate-limit key with the same ``ip:`` prefix our event log
    uses, so admin unblock by actor key matches storage keys cleanly."""
    return f'ip:{get_remote_address()}'

logger = logging.getLogger(__name__)
bp = Blueprint('auth', __name__, url_prefix='/auth')


def _stamp_login_seen(engine, username):
    from system_status.queries.last_seen import WEBAPP_SYSTEM, record_seen_at
    from system_status.timeutil import utcnow_naive
    try:
        with Session(engine) as status_session:
            record_seen_at(status_session, 'webapp', WEBAPP_SYSTEM, [username], utcnow_naive())
            status_session.commit()
    except Exception:
        logger.exception("last-seen ledger write failed for login: user=%s", username)


def _record_login_seen(username):
    """Stamp the last-seen ledger on its own status session; a login never waits for it.

    Called only from real logins: impersonation and dev auto-login also call
    login_user, which is why this is not a user_logged_in signal handler.
    """
    try:
        engine = db.engines['system_status']
    except Exception:
        logger.exception("last-seen ledger unavailable for login: user=%s", username)
        return
    if not current_app.config['LOGIN_SEEN_BACKGROUND']:
        return _stamp_login_seen(engine, username)
    # WARNING: a thread, not call_on_close. Logins waited 14-28 min inside this write when the
    # status primary stalled (2026-11-30), and gthread holds the upstream connection through
    # close(), so the next request the ingress sends on it would hang instead.
    threading.Thread(target=_stamp_login_seen, args=(engine, username),
                     name='login-last-seen', daemon=True).start()


def _redirect_for_role(auth_user):
    """Redirect to admin or user dashboard based on permissions.

    Gated on the same permission that gates the Admin nav tab so the
    redirect target is always something the user can actually access —
    including users granted admin via USER_PERMISSION_OVERRIDES rather
    than a group bundle.
    """
    from webapp.utils.rbac import has_permission_any_facility, Permission
    if has_permission_any_facility(auth_user, Permission.ACCESS_ADMIN_DASHBOARD):
        return redirect(url_for('admin_dashboard.index'))
    return redirect(url_for('user_dashboard.index'))


# ---------------------------------------------------------------------------
# Standard login/logout
# ---------------------------------------------------------------------------

@bp.route('/login', methods=['GET', 'POST'])
@_rate_limit.limiter.limit(
    lambda: current_app.config['RATELIMIT_AUTH_LOGIN'],
    key_func=_ip_key,
    methods=['POST'],
)
@_rate_limit.limiter.limit(
    lambda: current_app.config['RATELIMIT_ANON'],
    key_func=_ip_key,
    methods=['GET'],
)
def login():
    """Login page: renders SSO button (OIDC) or username/password form (stub).

    Rate limits are per-IP regardless of the user (the POST is the brute-force
    surface; nothing has authenticated yet) — both decorators pin ``key_func``
    to ``get_remote_address`` so attackers can't sidestep by varying usernames.
    """
    if current_user.is_authenticated:
        next_page = request.args.get('next')
        if next_page and is_safe_redirect(next_page):
            return redirect(next_page)
        return _redirect_for_role(current_user)

    auth_provider = current_app.config.get('AUTH_PROVIDER', 'stub')
    oidc_enabled = auth_provider == 'oidc'

    if request.method == 'POST' and not oidc_enabled:
        username = request.form.get('username')
        password = request.form.get('password')

        provider = get_auth_provider('stub', db_session=db.session)
        sam_user = provider.authenticate(username, password)

        if sam_user:
            auth_user = AuthUser(sam_user)

            remember = request.form.get('remember', False)
            impersonation.end()           # a fresh login never inherits an impersonation
            login_user(auth_user, remember=remember)
            logger.info("Login success (stub): user=%s", username)
            _record_login_seen(sam_user.username)

            next_page = request.args.get('next')
            if next_page and is_safe_redirect(next_page):
                return redirect(next_page)
            return _redirect_for_role(auth_user)
        else:
            logger.warning("Login failed (stub): user=%s", username)
            flash('Invalid username or password', 'error')

    # DEV_QUICK_LOGIN_USERS entries are 'username[:LABEL]' strings.
    # Split into (username, label) pairs for the template — label is
    # an optional cosmetic badge, blank for bare usernames.
    test_users = [
        tuple((entry.split(':', 1) + [''])[:2])
        for entry in current_app.config.get('DEV_QUICK_LOGIN_USERS', [])
    ]

    return render_template(
        'auth/login.html',
        test_users=test_users,
        oidc_enabled=oidc_enabled,
    )


# ---------------------------------------------------------------------------
# OIDC SSO routes
# ---------------------------------------------------------------------------

@bp.route('/oidc/login')
@_rate_limit.limiter.limit(
    lambda: current_app.config['RATELIMIT_ANON'],
    key_func=_ip_key,
)
def oidc_login():
    """Initiate OIDC authorization code flow — redirect to IdP."""
    oauth = current_app.extensions.get('oauth')
    if not oauth:
        flash('OIDC is not configured.', 'error')
        return redirect(url_for('auth.login'))

    callback_url = current_app.config.get('OIDC_REDIRECT_URI') or url_for(
        'auth.oidc_callback', _external=True
    )

    # Pop first: a stale target from an abandoned sign-in must not steer this one.
    session.pop('oidc_next', None)
    next_page = request.args.get('next', '')
    if next_page and is_safe_redirect(next_page):
        session['oidc_next'] = next_page

    logger.info("OIDC login initiated, redirecting to IdP")
    return oauth.entra.authorize_redirect(callback_url)


@bp.route('/oidc/callback')
@_rate_limit.limiter.limit(
    # Auth-attempt tier, same as the password login POST [PR295 P2-4] —
    # the callback performs the actual code-for-token exchange.
    lambda: current_app.config['RATELIMIT_AUTH_LOGIN'],
    key_func=_ip_key,
)
def oidc_callback():
    """Handle the OIDC IdP callback — exchange code for tokens and create session."""
    oauth = current_app.extensions.get('oauth')
    if not oauth:
        flash('OIDC is not configured.', 'error')
        return redirect(url_for('auth.login'))

    # An IdP-reported refusal (access_denied, login_required, ...) is a
    # non-event -- crawlers hit this URL with ?error=access_denied -- so it
    # gets one WARNING line, not the exception path's stack trace. The line
    # avoids the token "error": cirrus_healthcheck.sh greps for it.
    idp_error = request.args.get('error')
    if idp_error:
        logger.warning("OIDC callback refused by IdP: reason=%s description=%r ip=%s ua=%r",
                       idp_error, request.args.get('error_description', ''),
                       get_remote_address(), request.user_agent.string[:120])
        flash('Authentication was not completed. Please try again.', 'error')
        return redirect(url_for('auth.login'))

    try:
        provider = OIDCAuthProvider(
            db_session=db.session,
            oauth_client=oauth.entra,
            username_claim=current_app.config.get('OIDC_USERNAME_CLAIM', 'preferred_username'),
        )
        sam_user = provider.handle_callback()
    except Exception:
        logger.exception("OIDC callback failed")
        flash('Authentication failed. Please try again.', 'error')
        return redirect(url_for('auth.login'))

    if not sam_user:
        flash('Your account was not found in SAM or is inactive.', 'error')
        return redirect(url_for('auth.login'))

    auth_user = AuthUser(sam_user)
    impersonation.end()
    login_user(auth_user, remember=False)
    logger.info("OIDC login success: user=%s", sam_user.username)
    _record_login_seen(sam_user.username)

    next_page = session.pop('oidc_next', None)
    if next_page and is_safe_redirect(next_page):
        return redirect(next_page)
    return _redirect_for_role(auth_user)


# ---------------------------------------------------------------------------
# Logout
# ---------------------------------------------------------------------------

@bp.route('/logout')
@login_required
def logout():
    """Logout: clear Flask session; for OIDC, also redirect to IdP end-session."""
    username = current_user.username
    auth_provider = current_app.config.get('AUTH_PROVIDER', 'stub')
    # Pop before logout_user(): Flask-Login only clears its own keys, but
    # popping early makes the token's lifetime unambiguous.
    id_token = session.pop('oidc_id_token', None)
    # logout_user() clears only Flask-Login's keys; a stale impersonator id would let the
    # next person to log in on this browser "stop impersonating" into the admin's account.
    impersonation.end()
    logout_user()
    flash(f'Logged out {username}.', 'info')
    logger.info("Logout: user=%s provider=%s", username, auth_provider)

    if auth_provider == 'oidc':
        oauth = current_app.extensions.get('oauth')
        if oauth:
            try:
                metadata = oauth.entra.load_server_metadata()
                end_session_url = metadata.get('end_session_endpoint')
                if end_session_url:
                    # id_token_hint lets the IdP end the right session without
                    # an account-picker prompt [PR295 P1-3].
                    params = {
                        'post_logout_redirect_uri':
                            url_for('status_dashboard.index', _external=True),
                    }
                    if id_token:
                        params['id_token_hint'] = id_token
                    return redirect(f"{end_session_url}?{urlencode(params)}")
            except Exception:
                logger.exception("Failed to get OIDC end_session_endpoint")

    return redirect(url_for('status_dashboard.index'))
