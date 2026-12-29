# Contributing to SAM Queries

## Overview

**SAM (System for Allocation Management)** is NCAR's resource allocation and accounting system for managing HPC allocations, user accounts, and project tracking for Derecho, Casper, and other computational resources.

This repository provides:
- **Python ORM models** (SQLAlchemy 2.0) for the SAM database
- **CLI tool** (`sam-search`) for quick user/project lookups
- **REST API** (Flask) for programmatic access to SAM data
- **Comprehensive test suite** with schema validation (see [docs/TESTING.md](docs/TESTING.md))

## Quick Start for Impatient Users

Already have conda and credentials? Fast path:

```bash
# 1. Create environment
make conda-env

# 2. Create .env with your credentials (see Configuration section below)

# 3. Try the CLI
sam-search user <your_username>

# 4. Run tests (fast iteration)
pytest tests/ --no-cov
```

For local development with write access, continue to the full setup guide below.

## Full Setup Guide

### Prerequisites

**Required:**
- **Conda** (miniconda or anaconda)
- **Git**

**For local development database:**
- **Docker** (Docker Desktop or similar)
- **VPN access** to NCAR network (to clone production data)

**Database credentials:**
- Contact your project lead or CISL staff for read-only credentials to:
  - `sam-sql.ucar.edu` (production) - recommended for most development
  - `test-sam-sql.ucar.edu` (test instance)

### Initial Setup

#### Step 1: Create Conda Environment

From the project root directory:

```bash
make conda-env
```

This creates a local conda environment in `./conda-env/` with Python 3.13 and all dependencies.

**What happens:**
- Reads `conda-env.yaml` for package definitions
- Creates isolated environment (not installed globally)
- Installs SQLAlchemy, Flask, pytest, and other dependencies

**Time:** 2-5 minutes

#### Step 2: Configure Database Credentials

Create a `.env` file in the project root:

```bash
touch .env
chmod 600 .env  # Protect your credentials
```

**For read-only access** (recommended starting point):

```bash
# Production instance (read-only)
PROD_SAM_DB_USERNAME=your_username
PROD_SAM_DB_SERVER=sam-sql.ucar.edu
PROD_SAM_DB_PASSWORD='your_password'

# Use production credentials by default
SAM_DB_USERNAME=${PROD_SAM_DB_USERNAME}
SAM_DB_SERVER=${PROD_SAM_DB_SERVER}
SAM_DB_PASSWORD=${PROD_SAM_DB_PASSWORD}
```

**⚠️ Critical**: If your password contains special characters (`$`, `!`, `\`, etc.), **wrap it in single quotes**:
```bash
PROD_SAM_DB_PASSWORD='my$ecure!pa$$word'  # ✅ Correct
PROD_SAM_DB_PASSWORD=my$ecure!pa$$word    # ❌ Will fail - shell will expand $
```

**For local development** (optional, see Step 3):

```bash
# Local Docker instance (for CRUD operations)
LOCAL_SAM_DB_USERNAME=root
LOCAL_SAM_DB_SERVER=127.0.0.1
LOCAL_SAM_DB_PASSWORD=root

# Uncomment to use local instance instead:
#SAM_DB_USERNAME=${LOCAL_SAM_DB_USERNAME}
#SAM_DB_SERVER=${LOCAL_SAM_DB_SERVER}
#SAM_DB_PASSWORD=${LOCAL_SAM_DB_PASSWORD}
```

**Security notes:**
- The `.env` file is gitignored and will never be committed
- Never share your credentials or commit them to the repository
- Use read-only credentials unless you need to test CRUD operations

#### Step 3: Verify Setup

At this point, you should be able to use the CLI and run read-only tests:

```bash
# Activate the environment (if not already active)
source etc/config_env.sh

# Test database connection
sam-search user --search "a%" | head -20

# Run tests (fast, most will pass with read-only access)
pytest tests/ --no-cov
```

**Expected results:**
- CLI should display user information
- Tests: ~360+ passed, ~20 skipped (CRUD tests skipped without local DB)
- Execution time: ~32 seconds (parallel without coverage)

#### Step 4: Local Development Database (Optional)

**When do you need this?**
- Testing create/update/delete operations (CRUD)
- Faster query performance (local vs. remote)
- Working offline without VPN

**Setup:**

```bash
# 1. Start the MySQL container
cd containers/sam-sql-dev
make db-up

# 2. Clone a subset of production (reads .env for the hpc-reader credentials)
make clone
```

**What to expect:**
- **Time:** 10-20 minutes for initial clone
- **Size:** ~0.5 GB (subsetted from a multi-GB production database)
- **Success message:** `🎉 Done. Local clone is ready.` — a non-zero exit means a table, the views, or the orphan sweep failed; the log names it.

The clone script:
- Copies every base table's schema
- Copies small tables in full; large tables are emptied, windowed, or sampled per `containers/sam-sql-dev/config.yaml`
- Re-applies production's foreign keys and prunes orphaned rows
- Creates the database views

**⚠️ Important:**
- Local database is **not anonymized** and contains real PII (names, emails)
- Never push Docker volumes or database dumps to public repositories
- Only use for local development and testing

**Switch to local database:**

Edit your `.env` file:
```bash
# Comment out production, uncomment local
#SAM_DB_USERNAME=${PROD_SAM_DB_USERNAME}
#SAM_DB_SERVER=${PROD_SAM_DB_SERVER}
#SAM_DB_PASSWORD=${PROD_SAM_DB_PASSWORD}

SAM_DB_USERNAME=${LOCAL_SAM_DB_USERNAME}
SAM_DB_SERVER=${LOCAL_SAM_DB_SERVER}
SAM_DB_PASSWORD=${LOCAL_SAM_DB_PASSWORD}
```

**Verify local setup:**
```bash
cd ../..  # Back to project root
./tests/check_environment.sh
```

Should show:
- `SAM_DB_SERVER=127.0.0.1`
- List of all 97 tables
- Sample user records

## Usage Examples

### CLI Tool

The `sam-search` CLI provides quick access to user and project information:

```bash
# Search for a user (replace with actual username in your database)
sam-search user bruceb

# List user's projects
sam-search user bruceb --list-projects

# Search for users matching a pattern (SQL wildcards)
sam-search user --search "b%"

# Search for a project
sam-search project UCSU0092 --verbose

# Pattern search for projects
sam-search project --search "UCSU%"

# Find projects expiring soon (within 32 days)
sam-search project --upcoming-expirations

# Find projects that recently expired
sam-search project --recent-expirations --list-users

# Find users without active projects
sam-search user --abandoned

# Search including inactive projects
sam-search --inactive-projects user bruceb --list-projects
```

**Exit codes:**
- `0` - Success
- `1` - Not found
- `2` - Error
- `130` - Keyboard interrupt (Ctrl+C)

### Web UI

Launch the Flask web interface (preferred method using Docker Compose):

```bash
docker compose up
```

Access at `http://localhost:5050`

Alternatively, run directly (requires database configuration):
```bash
cd src/webapp
python run.py
```

**Features:**
- Browse users, projects, allocations
- View real-time usage and balances
- Search and filter capabilities
- RESTful API endpoints

### REST API

All API endpoints require authentication. Example queries:

```bash
# Get user details
http://127.0.0.1:5050/api/v1/users/<username>

# Get user's projects
http://127.0.0.1:5050/api/v1/users/<username>/projects

# Get project details
http://127.0.0.1:5050/api/v1/projects/<projcode>

# Get project members
http://127.0.0.1:5050/api/v1/projects/<projcode>/members

# Get project allocations with current usage
http://127.0.0.1:5050/api/v1/projects/<projcode>/allocations

# Get one allocation with usage
http://127.0.0.1:5050/api/v1/allocations/<allocation_id>

# List projects expiring soon
http://127.0.0.1:5050/api/v1/projects/expiring
```

All responses are JSON formatted using Marshmallow-SQLAlchemy schemas.

## Development Workflow

### Running Tests

```bash
# Run all tests (fast, parallel without coverage) - recommended for development
pytest tests/ --no-cov

# Run with coverage report
pytest tests/

# Run specific test file
pytest tests/integration/test_schema_validation.py -v

# Run tests matching a pattern
pytest tests/ -k "user" -v

# Generate HTML coverage report
pytest tests/ --cov-report=html
```

**Test categories:**
- **Query functions** (`test_query_functions.py`) - Targeted query function testing
- **Schema validation** (`test_schema_validation.py`) - Ensures ORM matches database
- **Basic queries** (`test_basic_read.py`) - Tests core ORM functionality
- **CRUD operations** (`test_crud_operations.py`) - Create/update/delete (requires local DB)
- **CLI integration** (`test_sam_search_cli.py`) - End-to-end CLI testing
- **API schemas** (`test_schemas.py`) - Marshmallow serialization tests
- **Views** (`test_views.py`) - Database view queries

**Expected results:** everything passes (a handful of environment-dependent
skips are normal). Current suite size and timings live in
[docs/TESTING.md](docs/TESTING.md) — the suite runs in parallel via
pytest-xdist against the isolated `mysql-test` container.

### Adding New Features

#### Adding ORM Models

1. **Create the model** in appropriate domain module:
   - Core entities: `sam/core/` (users, organizations)
   - Resources: `sam/resources/` (machines, allocations)
   - Accounting: `sam/accounting/` (accounts, charges)
   - Activity: `sam/activity/` (jobs, usage)

2. **Add to exports** in `sam/__init__.py`

3. **Create tests** in the matching `tests/unit/` module:
   ```python
   def test_new_model_count(session):
       count = session.query(NewModel).count()
       assert count >= 0
   ```

4. **Run schema validation**:
   ```bash
   cd tests && pytest integration/test_schema_validation.py -v
   ```

5. **Verify all tests pass**:
   ```bash
   cd tests && pytest -v
   ```

#### Adding API Endpoints

1. **Create Marshmallow schema** in `src/sam/schemas/` (serialization) or
   `src/sam/schemas/forms/` (POST/PUT form validation — see .claude/rules/webapp-ui.md §9
   for the handler tiers: `handle_htmx_form_post`, `CrudSpec`,
   `HtmxFormHandler`):
   ```python
   from sam.schemas import BaseSchema
   from marshmallow import fields

   class NewModelSchema(BaseSchema):
       class Meta:
           model = NewModel

       id = fields.Int()
       name = fields.Str()
   ```

2. **Add endpoint** in `src/webapp/api/`:
   ```python
   @bp.route('/newmodels/<int:id>')
   def get_newmodel(id):
       obj = db.session.get(NewModel, id)
       return NewModelSchema().dump(obj)
   ```

3. **Test manually** via browser/curl

4. **Add integration tests** (optional but recommended)

#### Adding CLI Features

1. **Add functionality** under `src/cli/` (a command class plus a Click entry
   point in `src/cli/cmds/`; see `src/cli/README.md`)

2. **Create integration tests** in `tests/unit/cli/test_sam_search_cli.py`:
   ```python
   def test_new_cli_feature():
       result = subprocess.run(
           ['sam-search', 'newfeature', '--arg'],
           capture_output=True, text=True
       )
       assert result.returncode == 0
       assert 'expected output' in result.stdout
   ```

3. **Test manually**:
   ```bash
   sam-search newfeature --help
   ```

4. **Run CLI test suite**:
   ```bash
   pytest tests/unit/cli/test_sam_search_cli.py -v
   ```

## Code Style & Best Practices

### General Guidelines

- **Follow existing patterns** - Browse similar code before implementing
- **Use type hints** where helpful (especially function signatures)
- **Write docstrings** with examples:
  ```python
  def get_user_projects(username: str) -> list[Project]:
      """Get all active projects for a user.

      Args:
          username: User's login name (e.g., 'benkirk')

      Returns:
          List of Project objects

      Example:
          >>> projects = get_user_projects('benkirk')
          >>> len(projects)
          5
      """
  ```
- **Comments explain "why"** not "what"
- **Add tests** for new features
- **Run schema validation** after ORM changes

### Comment budget

"Why, not what" is necessary but not sufficient — a 54-line essay explaining
a config value is all "why". Length is the other half of the rule:

| | budget |
|---|---|
| Module docstring | 10 lines |
| Function/method docstring | 1 line, unless the signature is genuinely ambiguous |
| `Args:` / `Returns:` block | omit when annotated parameter names already say it; keep `Raises:` when the exception is non-obvious |
| In-body comment | 3 lines |
| Config comment (`helm/`, `.env.example`, Dockerfiles) | state the constraint and the legal values |

Anything longer is a design document. Put it in `docs/`, and leave the
constraint plus the path.

**Always keep** a comment recording a real trap, a past production bug, or a
non-obvious invariant. Compress it to the constraint; never delete it. The
budget is about relocating rationale, not discarding it.

**Prose style**, enforced by `tests/unit/gates/test_docs.py`:

- American spelling. The check reads comments, docstrings and markdown only —
  never identifiers or string literals — so it can never demand a rename.
- No changelog phrasing. A comment says what is true now; repository history
  belongs in git and `docs/plans/`. This includes a comment arguing with its
  own earlier revision (`an earlier version of this docstring said...`), which
  is the same defect one level up.
  ✗ `This used to be a hand-copied duplicate, and the copy had drifted...`
  ✓ `Call the shared ladder; do not re-inline it -- a copy silently stopped
  passing action_id.`
- No emoji or decorative Unicode in code or config comments. Write `WARNING:`,
  `NOTE:`, `DO NOT`. Markdown is exempt; there the markers are navigation.

Measure with `scripts/doc_ratio.py`. `src/cli` at ~22% is the house baseline.
Background and the cleanup sprint: `docs/plans/DOC_SLIMMING.md`.

### SQLAlchemy Patterns

**DateTime handling:**
```python
from datetime import datetime

# ✅ DO - Database uses naive datetimes
now = datetime.now()

# ❌ DON'T - No timezone awareness
now = datetime.now(UTC)
```

**Primary keys:**
```python
# ✅ DO - Check database schema first
# Single column PK:
id = Column(Integer, primary_key=True, autoincrement=True)

# Composite PK:
__table_args__ = (
    PrimaryKeyConstraint('col1', 'col2', name='pk_tablename'),
)
```

**Relationships:**
```python
# ✅ DO - Always use back_populates for bidirectional relationships
class Project(Base):
    accounts = relationship('Account', back_populates='project')

class Account(Base):
    project = relationship('Project', back_populates='accounts')
```

### Common Pitfalls

❌ **DON'T**:
- Use `datetime.now(UTC)` - database uses naive datetimes
- Assume single-column primary keys - check database first
- Modify database schema - ORM follows database (database is source of truth)
- Skip schema validation tests after model changes
- Use `session.execute()` with plain strings - wrap with `text()`

✅ **DO**:
- Run schema validation tests before committing model changes
- Check actual database schema when in doubt (`SHOW CREATE TABLE`)
- Use bidirectional relationships with `back_populates`
- Write integration tests for CLI features
- Use proper exit codes (0=success, 1=not found, 2=error, 130=interrupt)
- Use `pytest tests/ --no-cov` for fast iteration (~32 seconds)
- Run with coverage before final commit (~97 seconds)

## Testing Philosophy

- **Schema validation is critical** - Prevents ORM/database drift
- **Integration tests preferred** - Test real workflows, not just units
- **Keep tests fast** - Full suite should run in ~1 minute
- **Test CLI output** - Users depend on consistent formatting
- **Use realistic test data** - Query actual database, don't mock everything

## Submitting Changes

1. **Create a feature branch** from the current development branch:
   ```bash
   git checkout -b feature/my-new-feature
   ```

2. **Make your changes** with clear, descriptive commits:
   ```bash
   git commit -m "Add user search by email address

   - Add User.search_by_email() method
   - Add CLI flag --email for user search
   - Add integration tests
   - Update documentation"
   ```

3. **Ensure all tests pass**:
   ```bash
   # Fast check
   pytest tests/ --no-cov

   # Full validation with coverage
   pytest tests/
   ```

4. **Run schema validation** (if you modified ORM):
   ```bash
   pytest tests/integration/test_schema_validation.py -v
   ```

5. **Submit a pull request** with:
   - Clear description of what changed and why
   - Test results
   - Any breaking changes noted
   - Screenshots/examples if relevant

## Troubleshooting

### Environment Issues

**"conda: command not found"**
- Install miniconda: https://docs.conda.io/en/latest/miniconda.html
- Or use system package manager: `brew install miniconda` (macOS)

**"make: command not found"**
- macOS: Install Xcode command line tools: `xcode-select --install`
- Linux: Install build essentials: `apt-get install build-essential`

**"ModuleNotFoundError: No module named 'sam'"**
- Activate conda environment: `source etc/config_env.sh`
- Check PYTHONPATH is set: `echo $PYTHONPATH` (should include `/path/to/sam-queries/src`)

### Database Connection Issues

**"Access denied for user"**
- Check password quoting in `.env` (wrap in single quotes if special characters)
- Verify credentials with direct mysql: `mysql -u username -h hostname -p`
- Ensure VPN connection is active (for remote databases)

**"Can't connect to MySQL server"**
- For local DB: Check Docker is running: `docker ps | grep local-sam-mysql`
- For remote DB: Check VPN connection
- Check hostname: `ping sam-sql.ucar.edu` or `ping 127.0.0.1`

**Bootstrap script fails**
- Ensure `.env` file is sourced: `source ../../.env`
- Check disk space: `df -h` (need ~2GB free)
- Verify Docker has resources allocated (Settings → Resources → increase memory to 4GB+)

### Test Failures

**"Schema validation failed"**
- Database schema changed - update ORM models to match
- Check database: `mysql ... -e "SHOW CREATE TABLE tablename\G"`
- Update model definition to match database

**"CRUD tests skipped"**
- Normal with read-only database access
- Set up local development database (Step 4) to run CRUD tests

**Tests timeout**
- Increase timeout in pytest.ini
- Check database connection performance
- Consider using local database for faster queries

### CLI Issues

**"sam-search: command not found"**
- Ensure package is installed: `pip install -e .` from project root
- Check that conda environment is activated
- Verify installation: `which sam-search`

**CLI returns "User not found" for known users**
- Check which database you're connected to: `echo $SAM_DB_SERVER`
- Local database may not have all users (subsetted data)
- Try production database for complete data

**CLI output is truncated**
- This is normal - use `--verbose` flag for full details
- Or redirect to file: `sam-search ... > output.txt`

## Getting Help

### Documentation Resources

- **[CLAUDE.md](CLAUDE.md)** - Cross-cutting conventions and pitfalls, plus an
  index of the topic rules in `.claude/rules/` (ORM models, API and
  serialization schemas, forms and htmx, notifications, charts, CLI, testing)

- **Inline documentation** - Most modules have detailed docstrings
  ```bash
  python3 -c "from sam.core import User; help(User)"
  ```

### Getting Support

- **Project team** - Contact your project lead or CISL staff
- **Issues** - File bug reports or feature requests in the issue tracker
- **Code review** - Pull requests are reviewed by maintainers; the house
  procedure is the `arc-toolkit:sam-pr-review` skill (the arc-toolkit plugin)

## Project Structure

```
sam-queries/
├── src/
│   ├── sam/                  # ORM models
│   │   ├── __init__.py      # Main exports
│   │   ├── base.py          # Base classes, mixins
│   │   ├── core/            # Users, organizations, groups
│   │   ├── resources/       # Resources, machines, facilities
│   │   ├── projects/        # Projects, contracts, areas
│   │   ├── accounting/      # Accounts, allocations, adjustments
│   │   ├── activity/        # Job activity (HPC, DAV, disk, archive)
│   │   ├── summaries/       # Charge summaries
│   │   ├── integration/     # XRAS integration
│   │   └── security/        # Roles, API credentials
│   ├── cli/                 # sam-search / sam-admin (see src/cli/README.md)
│   └── webapp/               # Flask web application
│       ├── api/             # REST API blueprints
│       ├── schemas/         # Marshmallow schemas
│       └── run.py           # Application entry point
├── tests/                   # Test suite
│   ├── test_basic_read.py           # Basic ORM queries
│   ├── test_crud_operations.py      # Create/update/delete
│   ├── test_schema_validation.py    # Schema drift detection
│   ├── test_sam_search_cli.py       # CLI integration tests
│   └── test_views.py                # Database views
├── containers/
│   └── sam-sql-dev/         # Docker setup for local development
├── .env                     # Your credentials (gitignored, you create this)
├── conda-env.yaml          # Conda dependencies
├── Makefile                # Build automation
└── CONTRIBUTING.md         # This file
```

## What's Next?

Once you have the environment set up:

1. **Explore the database** - Use the CLI to browse users and projects
2. **Run the test suite** - Understand how the ORM works
3. **Read [CLAUDE.md](CLAUDE.md)** - Deep dive into the architecture
4. **Start small** - Fix a bug, add a test, improve documentation
5. **Ask questions** - Don't hesitate to reach out to the team

Welcome to SAM Queries! 🚀
