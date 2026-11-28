# Testing Commands

Run all commands from the project root:

```powershell
cd C:\Users\Administrator\rag-ai-platform
```

## 1. Install testing dependencies

Run this only once, or after `requirements-test.txt` changes.

```powershell
venv\Scripts\python.exe -m pip install -r requirements-test.txt
```

Installs `pytest` for test execution and `allure-pytest` for Allure report data.

## 2. Run application test suite

```powershell
venv\Scripts\python.exe -m pytest -v
```

Runs all automated application tests. Terminal shows every test as `PASSED` or `FAILED`.

## 3. Run only the application test module

```powershell
venv\Scripts\python.exe -m app.tests.test_application
```

Runs the current application-layer tests only and prints detailed pass/fail status.

## 4. Run tests and create fresh Allure result files

```powershell
venv\Scripts\python.exe -m pytest -v --alluredir=allure-results --clean-alluredir
```

Runs the tests and writes machine-readable results to `allure-results`. `--clean-alluredir` removes results from the previous run first.

## 5. Generate the Allure HTML report

Run this after command 4.

```powershell
.\scripts\allure.ps1 generate allure-results -Clean -Output allure-report
```

Creates the visual HTML dashboard in `allure-report`.

## 6. Open the Allure report in the browser

```powershell
.\scripts\allure.ps1 open allure-report
```

Starts a local Allure server and opens the generated report in the browser.

## Recommended full workflow

Run these commands in order whenever you need a new report:

```powershell
venv\Scripts\python.exe -m pytest -v --alluredir=allure-results --clean-alluredir
.\scripts\allure.ps1 generate allure-results -Clean -Output allure-report
.\scripts\allure.ps1 open allure-report
```

## Failure artifacts

- Every failed test gets its traceback attached in Allure.
- Browser/UI tests that provide a `page` fixture automatically attach a full-page failure screenshot.
- Current application tests are service/unit tests, so they do not open a browser or generate screenshots unless a browser test is added.
