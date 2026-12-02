"""Single source of truth for third-party (vendored) assets.

Every third-party asset the webapp loads is vendored into ``static/vendor/``
and committed, so the CSP (``webapp/utils/csp.py``) collapses to ``'self'``.
Allowlisting a mega-CDN would let an injected ``<script src>`` sidestep CSP
entirely, and cache partitioning removed the shared-CDN benefit years ago.

Each entry pins the sha384 of its entry-point file;
``tests/unit/gates/test_vendor_assets.py`` re-hashes the committed files, so tampering
or an accidental edit fails CI. Compute with::

    openssl dgst -sha384 -binary <file> | openssl base64 -A

Upgrading: download, verify against the publisher's SRI where available, drop
it in ``static/vendor/``, update ``path`` + ``sha384`` together. Subresources
pulled in by relative path (Font Awesome ``../webfonts/``, Poppins woff2) ride
along in the same directory, integrity-protected by git itself.

An asset that must stay genuinely external gets ``url`` + ``integrity`` +
``crossorigin`` instead of ``path``, plus a ``csp_extra`` dict if it fetches
further resources at runtime. The CSP builder derives the policy from this
registry, so external origins flow into the header automatically.

Templates render these via the ``vendor_css()``/``vendor_js()`` macros; a
context processor in ``run.py`` exposes ``vendor_assets`` to every template.
"""

VENDOR_ASSETS = {
    # ---- CSS ----
    'poppins': {
        # Self-hosted Google Fonts Poppins v24 (weights 300-700) + local
        # @font-face sheet; sha384 covers our generated CSS entry point.
        'kind': 'css',
        'path': 'vendor/poppins/poppins.css',
        'sha384': 'sha384-CLbfPou1F0GY3Ht02socrZyF9lNSzFvzaq+d6KfPoZXaBxZ+vQCr7pa06VoJ3bEf',
    },
    'bootstrap-css': {
        'kind': 'css',
        'path': 'vendor/bootstrap-5.3.9/bootstrap.min.css',
        'sha384': 'sha384-yEPZ7jP9S0QKiUQ0m3jjsO4ProIW7wvR9gXkI7JOGa2XVsw53Yke2bsdkBbjmmiX',
    },
    'fontawesome-css': {
        # FA7 ships woff2-only webfonts (no ttf); family name is
        # "Font Awesome 7 Free" (see static/css/dashboard.css pseudo-elements).
        'kind': 'css',
        'path': 'vendor/fontawesome-7.3.1/css/all.min.css',
        'sha384': 'sha384-qrALq7+6jBOZIQsNnT6xGkMDru64qD6uTlDra39xrt2SoXl4pO3FX6Roz/RpR/BS',
    },
    # ---- JS ----
    'bootstrap-js': {
        'kind': 'js',
        'path': 'vendor/bootstrap-5.3.9/bootstrap.bundle.min.js',
        'sha384': 'sha384-WyOxWvTyr1QaMPfiPJSv76iReVthorl5uWlFtZPyK0IEB0hGzo9y5Bp9mYanr8Bu',
    },
    'htmx': {
        # The v2.0.11 GitHub release asset htmx.min.js; byte-identical to
        # jsdelivr npm/htmx.org@2.0.11/dist/htmx.min.js.
        'kind': 'js',
        'path': 'vendor/htmx/htmx-2.0.11.min.js',
        'sha384': 'sha384-2OatzQy1H+Zd/IIrjr1TcuDGqLXeHhbooAyJY1KdQMKnr4LZ22k31GBLdYKHmVjg',
    },
}


def vendor_assets_context_processor():
    return {'vendor_assets': VENDOR_ASSETS}
