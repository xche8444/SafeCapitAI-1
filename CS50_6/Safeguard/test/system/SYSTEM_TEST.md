# System Testing Report

## Project Overview

This project is a stock analysis and financial information platform that integrates stock market data, pattern detection, news analysis, machine learning models, and social discussion content into a single system. The system includes a frontend web interface, backend APIs, database operations, stock pattern detection modules, and external API integrations.

The project follows an Agile-style development process where different modules are developed and integrated continuously. The testing process focuses on validating that all major system components work correctly together and provide stable outputs for end users.

The repository contains several major components including:

* Frontend interface built with Vite and TypeScript
* Backend service modules
* Pattern detection modules
* News analysis modules
* Machine learning related modules
* Database and persistence modules
* API integration modules

This report is prepared based on the software testing concepts discussed in ELEC5618 Software Quality Engineering and summarizes both the planned system testing scope and the actual test execution results obtained from the current project implementation.

---

# 1. Test Objectives

The purpose of system testing is to validate whether the complete software system behaves according to the project requirements. The testing process focuses on both functional and non-functional requirements.

The objectives of this testing plan are:

* Verify that the frontend and backend communicate correctly
* Verify that stock data can be retrieved and displayed correctly
* Verify that pattern detection modules produce expected outputs
* Verify that database storage and retrieval functions work properly
* Verify that news and social discussion modules respond correctly
* Verify that invalid inputs and API failures are handled safely
* Verify that the system remains usable and stable under normal workloads

The testing approach follows black-box testing and scenario-based testing methods.

---

# 2. Scope of Testing

## Features to be Tested

The following modules are included in system testing:

| Module | Description |
| --- | --- |
| Frontend UI | User interaction and page navigation |
| Backend API | Communication between frontend and services |
| Pattern Detection | Detection of stock chart patterns |
| News Module | Retrieval and display of financial news |
| Database Operations | Storage and retrieval of stock information |
| API Integration | Communication with external services |
| Error Handling | Handling invalid input and unavailable APIs |

## Features Not Tested

The following are outside the scope of testing:

* Accuracy of real-world stock predictions
* Reliability of third-party APIs themselves
* Real financial trading operations
* Security penetration testing at enterprise level

---

# 3. Testing Environment

| Item | Environment |
| --- | --- |
| Operating System | macOS / Windows |
| Frontend Framework | Vite + TypeScript |
| Backend | Python |
| Database | Local project database |
| Browser | Chrome |
| Version Control | Git + GitHub |
| Testing Style | Manual system testing + pytest-based API system testing |

## Practical Environment Notes

For the current repository, the executable system tests are located in `Safeguard/test/system/` and are run against the backend service.

Required environment items for the current executable suite:

```bash
cd Safeguard
python -m pip install -r requirements.txt
python -m pip install pytest requests
redis-server  # required for live async detection queue tests
```

Minimum `.env` settings used by the current test suite:

```bash
DATABASE_URL=postgresql://<user>:<password>@<host>:<port>/<db>
ALLOW_DEV_TOKEN_LOGIN=true
DEMO_USER_EMAIL=demo@safeguard.local
REDIS_URL=redis://localhost:6379/0
# Optional strict mode:
SAFEGUARD_REQUIRE_REDIS=true
```

Recommended migration steps before running tests:

```bash
cd Safeguard
python db/migrate_phase0.py
python db/migrate_billing.py
python db/migrate_financial_events.py
```

---

# 4. Testing Strategy

The testing strategy combines several testing techniques introduced in the course.

## 4.1 Functional Testing

Functional testing is used to verify whether the system functions behave according to the requirements.

Examples:

* Searching stock symbols
* Displaying charts
* Returning detected patterns
* Displaying related news

Current implemented coverage in the repository includes:

* Authentication endpoints
* K-line data retrieval
* Billing status and credit update
* Detection request validation and result structure

## 4.2 Integration Testing

Integration testing verifies whether multiple modules communicate correctly together.

Examples:

* Frontend requests backend APIs
* Backend retrieves database records
* Backend calls external APIs
* Pattern detection outputs displayed on frontend

Current implemented coverage in the repository includes:

* Backend and database readiness checks
* Backend and billing flow integration
* Backend and async detection workflow integration

## 4.3 System Testing

System testing validates the complete workflow from the user perspective.

Examples:

* User searches a stock
* Backend processes request
* Pattern detection runs
* Result is displayed correctly

Current implemented coverage is backend-centric. The current suite validates end-to-end API workflows, but full frontend UI automation is not yet included in the automated system test suite.

## 4.4 Performance Testing

Basic performance testing is used to verify acceptable response time.

Example:

* Search results should normally appear within a few seconds under normal usage.

Current implemented coverage includes broad response-time smoke checks for
the health, watchlist, and news fallback endpoints. These checks are not load
tests; they are non-functional regression guards for normal local execution.

## 4.5 Regression Testing

Regression testing is performed after bug fixes or feature modifications to ensure previously working functions are not broken.

Current status: the existing `pytest test/system -q` run serves as the practical regression check for backend system behavior.

---

# 5. System Test Cases

## ST-01 Valid Stock Search

| Item | Description |
| --- | --- |
| Test Type | System / Functional |
| Purpose | Verify valid stock search workflow |
| Prerequisite | System is running normally |
| Input | Stock symbol: AAPL |
| Steps | Open system → Enter stock symbol → Click search |
| Expected Result | Stock information and chart are displayed |
| Exit Criteria | Test passes if stock data is shown correctly |
| Current Repository Mapping | `test_00_preflight.py`, `test_01_auth_market.py` |
| Current Coverage Status | Partially covered |

## ST-02 Invalid Stock Symbol

| Item | Description |
| --- | --- |
| Test Type | Functional |
| Purpose | Verify invalid input handling |
| Prerequisite | System is running normally |
| Input | Invalid stock symbol |
| Steps | Enter invalid symbol → Click search |
| Expected Result | Error message displayed without system crash |
| Exit Criteria | Test passes if system handles invalid input safely |
| Current Repository Mapping | `test_01_auth_market.py` |
| Current Coverage Status | Covered |

## ST-03 Pattern Detection Workflow

| Item | Description |
| --- | --- |
| Test Type | Integration / System |
| Purpose | Verify pattern detection integration |
| Prerequisite | Historical stock data available |
| Input | Valid stock symbol |
| Steps | Search stock → Trigger pattern detection |
| Expected Result | Pattern results displayed on frontend |
| Exit Criteria | Test passes if patterns are returned correctly |
| Current Repository Mapping | `test_03_detection_async.py` |
| Current Coverage Status | Mostly covered |

## ST-04 Database Storage

| Item | Description |
| --- | --- |
| Test Type | Integration |
| Purpose | Verify database save and retrieval |
| Prerequisite | Database connection active |
| Input | Stock query result |
| Steps | Save result → Retrieve saved data |
| Expected Result | Stored data matches retrieved data |
| Exit Criteria | Test passes if database operations succeed |
| Current Repository Mapping | `conftest.py`, `test_02_billing.py` |
| Current Coverage Status | Partially covered |

## ST-05 News Module Integration

| Item | Description |
| --- | --- |
| Test Type | Integration / System |
| Purpose | Verify news retrieval functionality |
| Prerequisite | News API available |
| Input | Stock symbol |
| Steps | Search stock → Open news section |
| Expected Result | Related news articles displayed |
| Exit Criteria | Test passes if news content loads correctly |
| Current Repository Mapping | `test_05_new_endpoints.py` |
| Current Coverage Status | Covered by new endpoint safety tests |

## ST-06 Commentary and Deep Report Integration

| Item | Description |
| --- | --- |
| Test Type | Integration / System |
| Purpose | Verify commentary and deep report streaming endpoints behave safely under normal and billing-fallback conditions |
| Prerequisite | Backend service and demo auth available |
| Input | Stock ticker and optional language |
| Steps | Call `/commentary` and `/deep-report/stream` with demo auth |
| Expected Result | Endpoint returns a safe response shape and SSE stream produces data events |
| Exit Criteria | Test passes if endpoint responses are structurally valid and do not crash |
| Current Repository Mapping | `test_05_new_endpoints.py` |
| Current Coverage Status | Covered |

## ST-07 API Failure Handling

| Item | Description |
| --- | --- |
| Test Type | Reliability Testing |
| Purpose | Verify safe handling of unavailable APIs |
| Prerequisite | External API temporarily unavailable |
| Input | Stock search request |
| Steps | Trigger request during API failure |
| Expected Result | Error message displayed without crash |
| Exit Criteria | Test passes if system remains stable |
| Current Repository Mapping | `test_01_auth_market.py`, `test_03_detection_async.py` |
| Current Coverage Status | Partially covered |

## ST-08 User Workflow Testing

| Item | Description |
| --- | --- |
| Test Type | Scenario-Based Testing |
| Purpose | Verify complete user interaction workflow |
| Prerequisite | System fully deployed |
| Input | Normal user operations |
| Steps | Search stock → View chart → View patterns → Return homepage |
| Expected Result | Workflow completed smoothly |
| Exit Criteria | Test passes if navigation works normally |
| Current Repository Mapping | No frontend E2E test yet |
| Current Coverage Status | Not yet covered |

## ST-09 Basic Performance Testing

| Item | Description |
| --- | --- |
| Test Type | Performance Testing |
| Purpose | Verify acceptable response speed |
| Prerequisite | System running under normal conditions |
| Input | Stock search request |
| Steps | Submit stock search |
| Expected Result | Result displayed within acceptable time |
| Exit Criteria | Test passes if response time remains stable |
| Current Repository Mapping | `test_06_performance_smoke.py` |
| Current Coverage Status | Basic smoke coverage implemented |

---

# 6. Traceability

The testing activities are linked to the main project requirements.

| Requirement | Related Test Cases |
| --- | --- |
| Stock search functionality | ST-01, ST-02 |
| Pattern detection | ST-03 |
| Database operations | ST-04 |
| News integration | ST-05 |
| Commentary and deep report integration | ST-06 |
| Reliability and error handling | ST-07 |
| User workflow usability | ST-08 |
| Performance requirements | ST-09 |

## Current Executable Suite Traceability

| Test File | Covered Areas |
| --- | --- |
| `conftest.py` | Backend reachability, DB readiness, shared auth and polling helpers |
| `test_00_preflight.py` | Service health, schema readiness |
| `test_01_auth_market.py` | Auth, valid stock retrieval, invalid symbol handling |
| `test_02_billing.py` | Billing visibility and credit mutation |
| `test_03_detection_async.py` | Detection submit, polling, result validation, cache access behavior |
| `test_04_auth_billing_social.py` | Auth verify/me, billing set-plan validation, social/news endpoint safety |
| `test_05_new_endpoints.py` | New endpoint coverage for watchlist, news fallback, fundamentals, financial events, commentary, and deep report stream |
| `test_06_performance_smoke.py` | Basic non-functional response-time smoke checks |
---

# 7. Risks and Limitations

Several risks may affect testing quality:

* External APIs may become temporarily unavailable
* Real-time stock data may change frequently
* Some modules are still under active development
* Performance testing is limited due to hardware and time constraints
* The current automated suite is backend-focused and does not fully validate frontend rendering behavior
* News and sentiment related warnings may appear if optional NLP resources are not installed
* Live asynchronous detection requires a reachable Redis queue; without Redis,
  the queue-dependent test is skipped unless strict Redis mode is enabled

---

# 8. Test Metrics

The following metrics are used during testing:

| Metric | Description |
| --- | --- |
| Pass Rate | Percentage of passed test cases |
| Failed Cases | Number of failed tests |
| Defect Count | Number of detected issues |
| Regression Errors | Previously fixed issues appearing again |

## Current Recorded Result

Latest verified system test run:

* `33 passed`
* `1 skipped` (`Redis queue not reachable at localhost:6379`)
* Command used: `pytest test/system -q`

---

# 9. Test Results Summary

The current executable system test suite was run successfully against the backend service and database environment.

| Item | Result |
| --- | --- |
| Test command | `pytest test/system -q` |
| Total collected tests | 34 |
| Passed | 33 |
| Failed assertions | 0 |
| Skipped | 1 |
| Overall executable pass rate | 100% for runnable tests in the current local environment |

### Executed Test Groups

| Test File | Result | Main Validation Scope |
| --- | --- | --- |
| `test_00_preflight.py` | Passed | Backend health and database schema readiness |
| `test_01_auth_market.py` | Passed | Authentication, market data retrieval, invalid symbol handling |
| `test_02_billing.py` | Passed | Billing status and demo credit update |
| `test_03_detection_async.py` | Partially passed | Async detection submission, validation, cached detection access; live polling requires Redis |
| `test_04_auth_billing_social.py` | Passed | Auth verification/me, billing plan validation, social/news endpoint shape safety |
| `test_05_new_endpoints.py` | Passed | Watchlist, fallback news, fundamentals, events, commentary, deep report stream |
| `test_06_performance_smoke.py` | Passed | Basic response-time smoke checks |

### Result Interpretation

The test results show that the current backend-oriented system test suite is stable for the configured API and database environment. Core service behavior including health checks, authentication, market data access, billing operations, endpoint fallback behavior, and basic response-time expectations has been verified successfully.

At the same time, the results also indicate that some planned system testing areas are not yet fully automated, especially frontend user workflow verification and stronger semantic validation for external-data modules. Live asynchronous detection requires Redis to be running before the queue-dependent test can execute.

### Stability Hardening Note (2026-05-14)

During full-suite execution, the async detection tests occasionally failed due to transient backend overload symptoms (request read timeout and temporary 5xx responses), especially when background jobs and database pressure overlapped.

To improve execution stability without weakening requirement intent, the following test-side hardening updates were applied:

* Added transient retry handling for detection job submission in `test_03_detection_async.py`
* Added transient retry handling for detection status polling in `conftest.py`
* Increased async job completion waiting budget for live-path polling
* Kept strict failure behavior for true terminal states (`failed`) and timeout budget exhaustion
* Allowed valid billing-gate responses (402/403) for forced live detection when environment plan restrictions apply
* Added a Redis queue preflight fixture so queue-dependent testing is clearly skipped or failed based on strict mode
* Added basic performance smoke tests to cover non-functional response-time expectations

These changes reduce false negatives caused by runtime contention while preserving meaningful assertions on API behavior and workflow correctness.

---

# 10. Conclusion

This testing plan focuses on validating the major workflows and integrations of the stock analysis platform. The automated tests currently cover backend communication, database readiness, authentication, billing, market data, pattern detection APIs, external-data fallbacks, streaming response shape, and basic performance smoke behavior.

The testing process follows software quality engineering concepts discussed in ELEC5618, including functional testing, integration testing, scenario-based testing, regression testing, and system testing. The overall objective is to improve software reliability, detect integration problems early, and ensure the platform behaves correctly under normal usage conditions.

At the current project stage, the repository includes a practical backend system test suite with clear traceability to the main requirements. Based on the latest execution result, all runnable tests passed, while the live async detection test correctly identified Redis as a missing optional environment precondition and was skipped. The next natural expansion areas are frontend E2E coverage and stronger content-level assertions for data-heavy modules.

---

# 11. Testing Evidence Screenshots

The following result images were generated from the latest local pytest execution
and can be used as visual evidence in the final testing report.
The original pytest output text files are stored in the same `evidence/`
folder, and the images are visual renderings of those real command outputs.

![Full system pytest result](./evidence/full_system_pytest.png)

![Targeted regression pytest result](./evidence/targeted_pytest.png)

![System testing evidence summary](./evidence/testing_evidence_summary.png)

References:

* ELEC5618 Software Test Plan Lecture Notes
* ELEC5618 Tools for Testing Lecture Notes
* ELEC5618 SQE in Agile Environments Lecture Notes
