import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

from app import app
from seed_demo import seed


class DashboardTests(unittest.TestCase):
    def test_paper_replay_and_historical_backtest(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "demo.sqlite3"
            seed(db)
            with patch.dict(os.environ, {"MARKET_DB": str(db), "MARKET_START_PAUSED": "1"}):
                self.check_dashboard()

    def check_dashboard(self):
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            try:
                deadline = time.monotonic() + 10
                while not server.started and thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(server.started, "The local FastAPI server failed to start")
                self.check_page(f"http://127.0.0.1:{port}")
            finally:
                server.should_exit = True
                thread.join(timeout=10)

    def check_page(self, url):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                page = browser.new_page(viewport={"width": 1200, "height": 1000})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                expect(page.get_by_role("button", name="Resume feed")).to_be_enabled()
                expect(page.get_by_text("unavailable", exact=True)).to_be_visible()
                expect(page.get_by_text("SMA(3)")).to_contain_text("$60,900.00")
                expect(page.get_by_text("SMA(8)")).to_contain_text("$61,187.50")
                page.evaluate("""() => {
                  window.replayStates = { status: [], crosses: [], open: false, position: [] };
                  new MutationObserver(() => {
                    const states = window.replayStates;
                    const paper = document.querySelector('section[aria-labelledby="paper-title"]');
                    if (!paper) return;
                    for (const cell of paper.querySelectorAll(".order-status")) {
                      if (!states.status.includes(cell.textContent)) states.status.push(cell.textContent);
                    }
                    const position = paper.querySelector(".account > div:nth-child(2) dd")?.textContent;
                    if (position && !states.position.includes(position)) states.position.push(position);
                    const cross = document.querySelector(".indicators span:last-child strong")?.textContent;
                    if (cross && !states.crosses.includes(cross)) states.crosses.push(cross);
                    states.open ||= document.querySelector(".chart-title").textContent.includes("awaiting close");
                  }).observe(document.querySelector("main"), { childList: true, subtree: true, characterData: true });
                }""")
                page.get_by_role("button", name="Replay", exact=True).click()
                expect(page.get_by_text("Replay finished (96 observations).")).to_be_visible(timeout=20_000)
                self.assertEqual(page.evaluate("window.replayStates"), {
                    "status": ["pending", "filled"], "crosses": ["Up", "Down"],
                    "open": True, "position": ["0.00 BTC", "0.01 BTC"],
                })
                paper = page.get_by_role("region", name="Replay paper account")
                expect(paper.get_by_role("row", name="buy", exact=False)).to_contain_text("$61,800.00")
                expect(paper.get_by_role("row", name="sell", exact=False)).to_contain_text("$61,300.00")
                expect(paper.locator("dd").nth(2)).to_have_text("$9,995.00")
                expect(paper.locator("dd").nth(3)).to_have_text("-$5.00")
                colors = page.locator("#chart canvas").evaluate_all("""canvases => {
                  const colors = { short: false, long: false };
                  for (const canvas of canvases) {
                    const pixels = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height).data;
                    for (let i = 0; i < pixels.length; i += 4) {
                      if (pixels[i] === 103 && pixels[i+1] === 197 && pixels[i+2] === 246) colors.short = true;
                      if (pixels[i] === 244 && pixels[i+1] === 189 && pixels[i+2] === 115) colors.long = true;
                    }
                  }
                  return colors;
                }""")
                self.assertEqual(colors, {"short": True, "long": True})
                page.get_by_role("button", name="Run backtest").click()
                backtest = page.get_by_role("region", name="Historical backtest")
                expect(backtest.get_by_text("24 completed candles", exact=False)).to_be_visible()
                expect(backtest.locator("dd").nth(2)).to_have_text("$9,995.00")
                expect(backtest.locator("dd").nth(5)).to_have_text("-0.05%")
                expect(backtest.get_by_role("row", name="filled", exact=False)).to_have_count(2)
                self.assertEqual(errors, [])
            finally:
                browser.close()
