"""``/request`` -- a New allocation request from someone with no SAM account.

Step 1 is the overview: every allocation type a visitor may file, with its limits, documents
and review cadence, before anything starts. Then the terms, the person (``RegisterForm`` with
/register's protections: CSRF, the per-IP, per-address and global POST tiers, the honeypot,
the human check) and the email confirmation, which files no NUSD ticket: the account waits
for an approved request. A confirmed row's signed draft token admits the request form.
Always mounted, independent of /register; every route 404s unless the visitor lever is on.
Design: docs/plans/implemented/XRAS_SUBMISSION_SPRINT2.md.
"""

import logging
from datetime import datetime, timedelta

from flask import (Blueprint, abort, current_app, make_response, redirect, render_template,
                   request, session, url_for)
from flask_limiter.util import get_remote_address
from flask_login import current_user
from marshmallow import ValidationError

from sam.core.account_requests import PURPOSE_SUBMISSION, AccountRequest
from sam.manage import management_transaction
from sam.manage.account_requests import register_request
from sam.queries.account_notices import build_verify_message
from sam.schemas.forms import RegisterForm, RegisterGateForm, VerifyCodeForm
from sam.xras.submission_preflight import is_yes_no
from webapp.auth.redirects import login_url
from webapp.extensions import db
from webapp.limiter import limiter as _rate_limit
from webapp.utils import human_check
from webapp.utils.htmx import institution_options, read_flag
from webapp.utils.notify import get_notifier
from webapp.dashboards.user.requests_routes import (NewRequestForm, award_lookup_fragment,
                                                    message_fragment)
from webapp.utils.form_handler import FormError
from webapp.utils.xras import interactive_config, report_opportunities, type_cards

from . import eula, tokens
from .common import (GATE_KEY, anon_tier as _anon_tier, email_key, email_tier, expired,
                     gate_accepted_at, gate_blocks, global_key, global_tier, ip_key as _ip_key,
                     person_form_context, post_tier as _post_tier, terms_page)

logger = logging.getLogger(__name__)
bp = Blueprint('allocation_request', __name__, url_prefix='/request')

_PERSON = ('email', 'first_name', 'last_name', 'middle_name', 'organization',
           'academic_status', 'residence_country', 'orcid', 'phone')


@bp.before_request
def _gates():
    """The visitor lever (404 when off), then the preview's login gate (/request's own flag)."""
    if not interactive_config().visitor_submit_configured:
        abort(404)
    if (current_app.config.get('ALLOCATION_REQUEST_LOGIN_REQUIRED', False)
            and not current_user.is_authenticated):
        return redirect(login_url())
    return None


def _draft_ttl() -> int:
    return int(current_app.config.get('REQUEST_DRAFT_TTL_DAYS', 30)) * 86400


def _status_days() -> int:
    """How long a draft link still opens the read-only status page; never under the draft's."""
    return max(int(current_app.config.get('REQUEST_STATUS_TTL_DAYS', 365)),
               int(current_app.config.get('REQUEST_DRAFT_TTL_DAYS', 30)))


def _cards(config):
    from sam.xras.audiences import VISITOR_AUDIENCES
    opportunities, outage = report_opportunities(config)
    return type_cards(opportunities, config, audiences=VISITOR_AUDIENCES), outage


def _open(opportunity_id):
    """``(opportunity, outage)``: the open opportunity a visitor may file under *opportunity_id*."""
    from sam.accounting.allocation_type_guide import public_guides
    opportunities, outage = report_opportunities(interactive_config())
    public = {g.xras_allocation_type_id for g in public_guides(db.session)}
    return next((o for o in opportunities
                 if o.get('opportunity_id') == opportunity_id and o.get('can_submit')
                 and o.get('allocation_type_id') in public), None), outage


def open_opportunity(opportunity_id):
    """The open opportunity a visitor may file under *opportunity_id*, or None."""
    return _open(opportunity_id)[0]


def _step(n, label):
    return {'num': n, 'of': 5, 'label': label}


@bp.route('/', strict_slashes=False)
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def overview():
    """Step 1: every allocation type a visitor may file, laid out before anything starts."""
    cards, outage = _cards(interactive_config())
    return render_template('register/request_overview.html', cards=cards, outage=outage,
                           step=_step(1, 'Choose an allocation'))


@bp.route('/terms')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def terms():
    return terms_page()


@bp.route('/institutions')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def institutions_fragment():
    return institution_options()


def _render_gate(opportunity, *, form=None, errors=(), field_errors=None):
    return render_template('register/request_gate.html', opportunity=opportunity,
                           form=form or {}, errors=list(errors),
                           field_errors=field_errors or {},
                           hidden={'opportunity_id': opportunity['opportunity_id']},
                           accept_url=url_for('allocation_request.accept'),
                           terms_url=url_for('allocation_request.terms'),
                           eula_html=eula.eula_html(), step=_step(2, 'Terms of use'))


def _render_person(opportunity, *, form=None, errors=(), field_errors=None):
    return render_template('register/request_person.html', opportunity=opportunity,
                           form=form or {}, errors=list(errors),
                           field_errors=field_errors or {}, hide_purpose=True,
                           event=None, locked_code=None, event_options=[],
                           human_check=human_check.provider(),
                           human_check_site_key=current_app.config.get('HUMAN_CHECK_SITE_KEY', ''),
                           form_action=url_for('allocation_request.submit',
                                               opportunity_id=opportunity['opportunity_id']),
                           institutions_url=url_for('allocation_request.institutions_fragment'),
                           submit_label='Confirm my email address',
                           step=_step(3, 'About you'), **person_form_context())


def _chosen_or_refuse(opportunity_id):
    opportunity = open_opportunity(opportunity_id)
    if opportunity is None:
        return None, render_template('register/request_closed.html',
                                     overview_url=url_for('allocation_request.overview'))
    return opportunity, None


@bp.route('/start/<int:opportunity_id>')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def start(opportunity_id):
    opportunity, refusal = _chosen_or_refuse(opportunity_id)
    if refusal:
        return refusal
    return _render_gate(opportunity) if gate_blocks() else _render_person(opportunity)


@bp.route('/accept', methods=['POST'], strict_slashes=False)
@_rate_limit.limiter.limit(_post_tier, key_func=_ip_key, methods=['POST'])
def accept():
    try:
        opportunity_id = int(request.form.get('opportunity_id') or 0)
    except ValueError:
        opportunity_id = 0
    opportunity, refusal = _chosen_or_refuse(opportunity_id)
    if refusal:
        return refusal
    try:
        RegisterGateForm().load(request.form)
    except ValidationError as exc:
        field_errors, form_level = RegisterGateForm.split_errors(exc.messages)
        return _render_gate(opportunity, form=request.form, errors=form_level,
                            field_errors=field_errors)
    session[GATE_KEY] = datetime.now().isoformat()
    return redirect(url_for('allocation_request.start', opportunity_id=opportunity_id))


@bp.route('/start/<int:opportunity_id>', methods=['POST'])
@_rate_limit.limiter.limit(_post_tier, key_func=_ip_key, methods=['POST'])
@_rate_limit.limiter.limit(email_tier, key_func=email_key, methods=['POST'])
@_rate_limit.limiter.limit(global_tier, key_func=global_key, methods=['POST'])
def submit(opportunity_id):
    raw = request.form
    if (raw.get('website') or '').strip():
        logger.warning('request honeypot tripped from %s', get_remote_address())
        return redirect(url_for('allocation_request.pending',
                                token=tokens.request_token(tokens.SALT_REQUEST_PAGE, 0, 0)))
    opportunity, refusal = _chosen_or_refuse(opportunity_id)
    if refusal:
        return refusal
    if gate_blocks():
        return _render_gate(opportunity)
    try:
        data = RegisterForm().load(raw)
    except ValidationError as exc:
        field_errors, form_level = RegisterForm.split_errors(exc.messages)
        return _render_person(opportunity, form=raw, errors=form_level,
                              field_errors=field_errors)
    human_error = human_check.verify(raw)
    if human_error:
        return _render_person(opportunity, form=raw, errors=[human_error])

    now = datetime.now()
    ttl = tokens.verify_ttl_hours()
    code = tokens.new_code()
    accepted_at = gate_accepted_at()
    with management_transaction(db.session):
        row = register_request(db.session, purpose=PURPOSE_SUBMISSION, clock=now,
                               source_ip=get_remote_address(),
                               purpose_note=f"New request: {opportunity['opportunity_name']}",
                               eula_sha=eula.eula_sha() if accepted_at else None,
                               eula_accepted_at=accepted_at,
                               **{k: data.get(k) for k in _PERSON})
        row.set_verification(tokens.code_hash(row.account_request_id, code),
                             now + timedelta(hours=ttl))
    link = tokens.request_token(tokens.SALT_REQUEST_LINK, row.account_request_id, opportunity_id)
    message = build_verify_message(
        row, verify_url=url_for('allocation_request.verify', token=link, _external=True),
        code=code, expires_hours=ttl, eula_text=eula.eula_text(), eula_html=eula.eula_html())
    result = get_notifier().send(message)
    logger.info('request registration %s for %s: verification mail %s',
                row.account_request_id, row.email, result.status)
    session.pop(GATE_KEY, None)
    page = tokens.request_token(tokens.SALT_REQUEST_PAGE, row.account_request_id, opportunity_id)
    return redirect(url_for('allocation_request.pending', token=page,
                            sent=int(result.status in ('sent', 'redirected'))))


def _row(token, salt, max_age):
    read = tokens.read_request_token(token, salt, max_age=max_age)
    if read is None:
        return None, None
    row_id, opportunity_id, _ = read
    row = db.session.get(AccountRequest, row_id) if row_id else None
    if row is None or row.purpose != PURPOSE_SUBMISSION:
        return None, None
    return row, opportunity_id


def _expired():
    return expired(again_label='start again', again_url=url_for('allocation_request.overview'))


def _to_draft(row, opportunity_id):
    """The verified row's way into the request form.

    The row names its XRAS placeholder here, before any write, whoever verified it (the
    visitor, or an operator's Verify on a deployment with mail off), so a retry or a resume
    can never mint a second one.
    """
    from sam.queries.xras_accounts import sam_placeholder_username
    if not row.xras_username:
        with management_transaction(db.session):
            row.attach_placeholder(sam_placeholder_username(row.account_request_id))
    token = tokens.request_token(tokens.SALT_REQUEST_DRAFT, row.account_request_id,
                                 opportunity_id, verified_at=row.verified_at)
    return redirect(url_for('allocation_request.draft', token=token))


def _confirm(row, opportunity_id):
    """Verified by the visitor: no NUSD ticket, which waits for an approved request."""
    if not row.is_verified:
        # Whole seconds: the draft token binds the stamp, and DATETIME would round.
        with management_transaction(db.session):
            row.mark_verified('self', clock=datetime.now().replace(microsecond=0))
    return _to_draft(row, opportunity_id)


@bp.route('/pending/<token>')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def pending(token):
    row, opportunity_id = _row(token, tokens.SALT_REQUEST_PAGE, tokens.pending_page_ttl_seconds())
    if row is None:
        return _expired()
    if row.is_verified:
        return _to_draft(row, opportunity_id)
    return _render_pending(row, token, mail_sent=read_flag(request.args, 'sent', True))


def _render_pending(row, token, *, mail_sent, form=None, errors=()):
    return render_template('register/request_pending.html', row=row, token=token,
                           mail_sent=mail_sent, form=form or {}, errors=list(errors),
                           expires_hours=tokens.verify_ttl_hours(),
                           code_action=url_for('allocation_request.pending_code', token=token),
                           again_url=url_for('allocation_request.overview'),
                           again_label='start again', step=_step(4, 'Confirm your email'))


@bp.route('/pending/<token>', methods=['POST'])
@_rate_limit.limiter.limit('10 per hour', methods=['POST'],
                           key_func=lambda: f'request-verify:{request.view_args.get("token", "")[:64]}')
def pending_code(token):
    """The typed six-digit code; an address the help desk already confirmed goes straight on."""
    row, opportunity_id = _row(token, tokens.SALT_REQUEST_PAGE, tokens.pending_page_ttl_seconds())
    if row is None:
        return _expired()
    if row.is_verified:
        return _to_draft(row, opportunity_id)
    mail_sent = read_flag(request.form, 'sent', True)
    try:
        data = VerifyCodeForm().load(request.form)
    except ValidationError:
        return _render_pending(row, token, mail_sent=mail_sent, form=request.form,
                               errors=[VerifyCodeForm.BAD_FORMAT])
    if not tokens.code_matches(row, data['code']):
        return _render_pending(row, token, mail_sent=mail_sent, form=request.form,
                               errors=[VerifyCodeForm.WRONG])
    return _confirm(row, opportunity_id)


@bp.route('/verify/<token>')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def verify(token):
    row, opportunity_id = _row(token, tokens.SALT_REQUEST_LINK, tokens.verify_ttl_seconds())
    if row is None:
        return _expired()
    return _confirm(row, opportunity_id)


def draft_row(token, *, max_age=None):
    """``(row, opportunity_id)`` for a draft token still bound to the row's verification, else Nones."""
    read = tokens.read_request_token(token, tokens.SALT_REQUEST_DRAFT,
                                     max_age=max_age or _draft_ttl())
    if read is None:
        return None, None
    row_id, opportunity_id, stamp = read
    row = db.session.get(AccountRequest, row_id)
    if (row is None or row.purpose != PURPOSE_SUBMISSION or not row.is_verified
            or stamp != tokens.invite_stamp(row.verified_at)):
        return None, None
    return row, opportunity_id


def _filed(row):
    """The newest submission under *row* that still stands (any state but aborted), else None."""
    from sam.integration.xras_submission import submissions_for_registration
    rows = submissions_for_registration(db.session, row.account_request_id)
    return rows[0] if rows else None


def _filing_facts(submission, opportunity_id):
    """What a filed request says back to its visitor: number, title, type, cadence, amounts.

    Names come from the opportunity XRAS offers now; an outage or a closed one leaves the
    type and the amounts out, never the page.
    """
    from sam import fmt
    from sam.accounting.allocation_type_guide import public_guides
    payload = submission.payload_dict if submission is not None else {}
    opportunities, _ = report_opportunities(interactive_config())
    opp = next((o for o in opportunities if o.get('opportunity_id') == opportunity_id), None) or {}
    views = {r['resource_id']: r for r in opp.get('resources') or ()}
    resources = []
    for asked in payload.get('resources') or ():
        view = views.get(asked.get('resource_id'))
        if view is None:
            continue
        yes_no = is_yes_no(view.get('units'))
        resources.append({'name': view.get('name'),
                          # Exact, as the review showed it: the receipt is the record of what was asked.
                          'amount': 'Yes' if yes_no else fmt.number(asked.get('amount'), raw=True),
                          'units': '' if yes_no else fmt.unit_label(view.get('units'))})
    guide = next((g for g in public_guides(db.session)
                  if g.xras_allocation_type_id == opp.get('allocation_type_id')), None)
    return {'request_number': submission.request_number if submission is not None else None,
            'title': payload.get('title') or '', 'resources': resources,
            'allocation_type': opp.get('opportunity_name') or (guide.title if guide else ''),
            'cadence': (guide.cadence if guide else '') or ''}


def _send_receipt(row, submission, opportunity_id, token):
    """Mail the visitor the receipt for *submission*; the DeliveryResult."""
    from sam.queries.account_notices import build_allocation_receipt_message
    from webapp.utils.notify import public_url_for
    message = build_allocation_receipt_message(
        row, submission_id=submission.xras_submission_id,
        submitted_at=submission.submitted_time, status_days=_status_days(),
        status_url=public_url_for('allocation_request.status', token=token),
        **_filing_facts(submission, opportunity_id))
    result = get_notifier().send(message)
    logger.info('request registration %s: receipt for submission %s %s',
                row.account_request_id, submission.xras_submission_id, result.status)
    return result


def _to_status(token):
    """To the status page; an htmx request gets the whole-page redirect, not a swapped body."""
    url = url_for('allocation_request.status', token=token)
    if request.headers.get('HX-Request'):
        response = make_response('', 200)
        response.headers['HX-Redirect'] = url
        return response
    return redirect(url)


class _VisitorNewRequest(NewRequestForm):
    """A confirmed visitor's New: the opportunity fixed by the token, no SAM user and no admin.

    The PI is the placeholder the row names; the flow mints it in XRAS as its first step.
    """

    roster_private = True
    names_sam_users = False

    def __init__(self, row, opportunity_id, token):
        super().__init__()
        self.row, self.opportunity_id, self.token = row, opportunity_id, token
        self.request_urls = {
            'award_lookup': url_for('allocation_request.award_lookup', token=token),
            'terms': url_for('allocation_request.terms'),
            'done': url_for('allocation_request.status', token=token),
            'where': "this request's status page"}

    def _arm(self, config):
        if not config.visitor_submit_configured:
            raise FormError('New requests from this page are not enabled here.')

    def _opportunities(self, config):
        opportunity, outage = _open(self.opportunity_id)
        if outage:
            raise FormError('XRAS is not answering, so the request cannot continue now.')
        if opportunity is None:
            raise FormError('That allocation is no longer open. Choose another from the start.')
        return [opportunity]

    def _chosen_id(self):
        return self.opportunity_id

    def _pi(self):
        return None

    def _pi_username(self):
        return self.row.xras_username

    def _institution_name(self):
        return self.row.organization

    def _pi_email(self):
        return self.row.email

    def _post_url(self):
        return url_for('allocation_request.draft_post', token=self.token)

    def _type_url(self):
        return None

    def _check_admin(self, data, errors):
        data['admin_username'] = None

    def _expected_messages(self, messages):
        """SAM will not hold the PI until the account exists: its 422 is the approval's step.

        The placeholder's own person messages (as PI, as a roster name, as the affiliation
        the code lookup wants); anything naming someone else still counts.
        """
        from sam.queries.xras_requests import person_username
        return [m for m in messages if person_username(m) == self._pi_username()]

    def draft(self, data):
        from dataclasses import replace
        draft = super().draft(data)
        return replace(draft, sam=replace(draft.sam, registration_id=self.row.account_request_id))

    def _file(self, flow, draft, eula):
        return flow.request_action(self._sessions(), draft,
                                   actor=f'registration:{self.row.account_request_id}',
                                   xa_user=self.row.xras_username, eula=eula, door='visitor')

    def after_commit(self, data):
        """A filed request mails its receipt; a failed send is logged, never the filing's failure."""
        from sam.integration.xras_submission import XrasSubmission
        super().after_commit(data)
        outcome = data.get('outcome')
        if outcome is None or not outcome.succeeded or not outcome.submission_id:
            return
        submission = db.session.get(XrasSubmission, outcome.submission_id)
        if submission is None:
            return
        data['filed_number'] = submission.request_number
        try:
            sent = _send_receipt(self.row, submission, self.opportunity_id, self.token)
        except Exception:                                       # noqa: BLE001
            logger.exception('request registration %s: receipt for submission %s failed',
                             self.row.account_request_id, outcome.submission_id)
            return
        if sent.status in ('sent', 'redirected'):
            data['receipt_to'] = self.row.email

    def on_success(self, data):
        self._ctx = dict(self._ctx, filed_number=data.get('filed_number'),
                         receipt_to=data.get('receipt_to'))
        return super().on_success(data)


@bp.route('/draft/<token>')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def draft(token):
    """Step 5: the request itself, for a confirmed visitor; the form loads into its panel.

    A request already filed (Back from the outcome) goes to its status rather than filing
    twice; only an aborted one may be filed again.
    """
    row, opportunity_id = draft_row(token)
    if row is None:
        return _expired()
    if _filed(row) is not None:
        return _to_status(token)
    return render_template('register/request_draft.html', row=row,
                           opportunity=open_opportunity(opportunity_id),
                           form_url=url_for('allocation_request.draft_fragment', token=token),
                           overview_url=url_for('allocation_request.overview'),
                           step=_step(5, 'Your request'))


@bp.route('/draft/<token>/form')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def draft_fragment(token):
    """Page one of the visitor's New, into the panel; a refusal renders as a message."""
    row, opportunity_id = draft_row(token)
    if row is None:
        abort(404)
    if _filed(row) is not None:
        return _to_status(token)
    handler = _VisitorNewRequest(row, opportunity_id, token)
    try:
        ctx = handler.gate()
    except FormError as exc:
        return message_fragment('The request cannot continue', ' '.join(exc.errors))
    return render_template(handler.template, errors=[], field_errors={}, form=None, **ctx)


@bp.route('/draft/<token>', methods=['POST'])
@_rate_limit.limiter.limit(_post_tier, key_func=_ip_key, methods=['POST'])
def draft_post(token):
    row, opportunity_id = draft_row(token)
    if row is None:
        return _expired()
    if _filed(row) is not None:
        return _to_status(token)
    return _VisitorNewRequest(row, opportunity_id, token).handle()


@bp.route('/draft/<token>/award-lookup')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def award_lookup(token):
    if draft_row(token)[0] is None:
        abort(404)
    return award_lookup_fragment(request_urls={
        'award_lookup': url_for('allocation_request.award_lookup', token=token)})


@bp.route('/status/<token>')
@_rate_limit.limiter.limit(_anon_tier, key_func=_ip_key)
def status(token):
    """Where a visitor's request stands: the confirmation, then the filing SAM made."""
    from sam.integration.xras_submission import submissions_for_registration
    row, opportunity_id = draft_row(token, max_age=_status_days() * 86400)
    if row is None:
        return _expired()
    rows = submissions_for_registration(db.session, row.account_request_id, include_aborted=True)
    submission = rows[0] if rows else None
    from sam.projects.projects import Project
    from sam.queries.xras_accounts import active_holder
    project = (db.session.get(Project, submission.project_id)
               if submission is not None and submission.project_id else None)
    # Released with no ticket: the address already has an account, so the request will
    # appear under it once the placeholder merges.
    existing = row.is_fulfilled or (row.requested_at is not None
                                    and active_holder(db.session, row.email) is not None)
    facts = (_filing_facts(submission, opportunity_id)
             if submission is not None and submission.state in ('submitted', 'applied') else None)
    return render_template('register/request_status.html', row=row, submission=submission,
                           project=project, existing_account=existing, facts=facts,
                           draft_url=url_for('allocation_request.draft', token=token),
                           step=_step(5, 'Your request'))
