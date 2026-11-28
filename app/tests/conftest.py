
"""Shared pytest reporting hooks.

For browser-based tests, provide a Playwright/Selenium-compatible ``page``
fixture. On failure, its screenshot is automatically attached to Allure.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

import allure
import pytest


@pytest.fixture
def tmp_path():
    """Provide an isolated temporary path without Pytest's Windows symlink cleanup."""
    with TemporaryDirectory(prefix="samarth-egov-ai-") as directory:
        yield Path(directory)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()

    if report.when != "call" or not report.failed:
        return

    allure.attach(
        report.longreprtext,
        name="Failure traceback",
        attachment_type=allure.attachment_type.TEXT,
    )

    page = item.funcargs.get("page")
    if page is None:
        return

    try:
        screenshot = page.screenshot(full_page=True)
        allure.attach(
            screenshot,
            name="Failure screenshot",
            attachment_type=allure.attachment_type.PNG,
        )
    except Exception as error:
        allure.attach(
            f"Could not capture failure screenshot: {error}",
            name="Screenshot capture error",
            attachment_type=allure.attachment_type.TEXT,
        )
