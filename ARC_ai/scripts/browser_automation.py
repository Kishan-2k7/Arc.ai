import asyncio
import json
import os
from pathlib import Path
from typing import Optional, Dict, Any, List
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright


class BrowserAutomation:
    """Playwright-based browser automation for YouTube and web tasks."""

    def __init__(self, user_data_dir: Optional[str] = None, headless: bool = False):
        self.user_data_dir = user_data_dir or os.path.join(
            os.environ.get('LOCALAPPDATA', ''), 'ARC_ai', 'browser_profile'
        )
        self.headless = headless
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self._initialized = False

    async def initialize(self) -> Dict[str, Any]:
        """Initialize Playwright browser with persistent context."""
        try:
            Path(self.user_data_dir).mkdir(parents=True, exist_ok=True)

            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=self.user_data_dir,
                headless=self.headless,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                ],
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            )
            self.context = self.browser
            self.page = await self.context.new_page()
            self._initialized = True

            await self.page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                window.chrome = { runtime: {} };
            """)

            return {"success": True, "message": "Browser initialized", "user_data_dir": self.user_data_dir}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def navigate(self, url: str, wait_until: str = "networkidle") -> Dict[str, Any]:
        """Navigate to a URL."""
        if not self._initialized:
            init_result = await self.initialize()
            if not init_result["success"]:
                return init_result

        try:
            response = await self.page.goto(url, wait_until=wait_until, timeout=30000)
            return {
                "success": True,
                "url": self.page.url,
                "title": await self.page.title(),
                "status": response.status if response else None
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def click(self, selector: str, wait_for_navigation: bool = False) -> Dict[str, Any]:
        """Click an element by selector."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            if wait_for_navigation:
                async with self.page.expect_navigation(wait_until="networkidle"):
                    await self.page.click(selector, timeout=10000)
            else:
                await self.page.click(selector, timeout=10000)
            return {"success": True, "message": f"Clicked {selector}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def fill(self, selector: str, value: str) -> Dict[str, Any]:
        """Fill an input field."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            await self.page.fill(selector, value, timeout=10000)
            return {"success": True, "message": f"Filled {selector} with {value}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def wait_for_selector(self, selector: str, timeout: int = 10000) -> Dict[str, Any]:
        """Wait for an element to appear."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            await self.page.wait_for_selector(selector, timeout=timeout)
            return {"success": True, "message": f"Element {selector} found"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_text(self, selector: str) -> Dict[str, Any]:
        """Get text content of an element."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            text = await self.page.text_content(selector, timeout=5000)
            return {"success": True, "text": text}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_attribute(self, selector: str, attribute: str) -> Dict[str, Any]:
        """Get attribute of an element."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            value = await self.page.get_attribute(selector, attribute, timeout=5000)
            return {"success": True, "value": value}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def evaluate(self, script: str) -> Dict[str, Any]:
        """Execute JavaScript in page context."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            result = await self.page.evaluate(script)
            return {"success": True, "result": result}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def scroll(self, pixels: int = 500) -> Dict[str, Any]:
        """Scroll the page."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            await self.page.evaluate(f"window.scrollBy(0, {pixels})")
            await asyncio.sleep(0.5)
            return {"success": True, "message": f"Scrolled {pixels}px"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def screenshot(self, path: str, full_page: bool = False) -> Dict[str, Any]:
        """Take a screenshot."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            await self.page.screenshot(path=path, full_page=full_page)
            return {"success": True, "path": path}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # YouTube-specific methods

    async def youtube_search(self, query: str) -> Dict[str, Any]:
        """Search YouTube and return first video result."""
        search_url = f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}"
        nav_result = await self.navigate(search_url)
        if not nav_result["success"]:
            return nav_result

        await self.wait_for_selector("ytd-video-renderer")
        await asyncio.sleep(1)

        videos = await self.page.query_selector_all("ytd-video-renderer")
        if not videos:
            return {"success": False, "error": "No videos found"}

        first_video = videos[0]
        title_elem = await first_video.query_selector("#video-title")
        title = await title_elem.get_attribute("title") if title_elem else "Unknown"
        href = await title_elem.get_attribute("href") if title_elem else None

        return {
            "success": True,
            "title": title,
            "url": f"https://www.youtube.com{href}" if href else None,
            "video_element": first_video
        }

    async def youtube_open_channel(self, channel_handle: str) -> Dict[str, Any]:
        """Open a YouTube channel's videos page."""
        url = f"https://www.youtube.com/@{channel_handle}/videos"
        return await self.navigate(url)

    async def youtube_play_latest_video(self, channel_handle: str) -> Dict[str, Any]:
        """Open channel and play the latest video."""
        nav_result = await self.youtube_open_channel(channel_handle)
        if not nav_result["success"]:
            return nav_result

        await self.wait_for_selector("ytd-rich-grid-media")
        await asyncio.sleep(1)

        videos = await self.page.query_selector_all("ytd-rich-grid-media")
        if not videos:
            return {"success": False, "error": "No videos found on channel"}

        first_video = videos[0]
        link = await first_video.query_selector("a#thumbnail")
        if link:
            await link.click()
            await self.wait_for_selector("video.html5-main-video", timeout=15000)
            await asyncio.sleep(2)
            return {"success": True, "message": "Playing latest video"}

        return {"success": False, "error": "Could not find video link"}

    async def youtube_play_video(self, video_url: str) -> Dict[str, Any]:
        """Open and play a specific YouTube video."""
        nav_result = await self.navigate(video_url)
        if not nav_result["success"]:
            return nav_result

        await self.wait_for_selector("video.html5-main-video", timeout=15000)
        await asyncio.sleep(2)
        return {"success": True, "message": "Video playing"}

    async def youtube_get_video_info(self) -> Dict[str, Any]:
        """Get current video info (title, duration, etc.)."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            title = await self.page.title()
            video_elem = await self.page.query_selector("video.html5-main-video")

            duration = 0
            current_time = 0
            if video_elem:
                duration = await video_elem.evaluate("el => el.duration")
                current_time = await video_elem.evaluate("el => el.currentTime")

            return {
                "success": True,
                "title": title.replace(" - YouTube", ""),
                "duration": duration,
                "current_time": current_time,
                "url": self.page.url
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def youtube_play_pause(self) -> Dict[str, Any]:
        """Toggle play/pause on current video."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            await self.page.keyboard.press("k")
            return {"success": True, "message": "Toggled play/pause"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def youtube_set_volume(self, level: int) -> Dict[str, Any]:
        """Set YouTube player volume (0-100)."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            level = max(0, min(100, level))
            await self.page.evaluate(f"""
                const video = document.querySelector('video.html5-main-video');
                if (video) video.volume = {level / 100};
            """)
            return {"success": True, "message": f"YouTube volume set to {level}"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def youtube_fullscreen(self) -> Dict[str, Any]:
        """Toggle fullscreen."""
        if not self._initialized:
            return {"success": False, "error": "Browser not initialized"}

        try:
            await self.page.keyboard.press("f")
            return {"success": True, "message": "Toggled fullscreen"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def close(self) -> Dict[str, Any]:
        """Close browser and cleanup."""
        try:
            if self.context:
                await self.context.close()
            if self.playwright:
                await self.playwright.stop()
            self._initialized = False
            return {"success": True, "message": "Browser closed"}
        except Exception as e:
            return {"success": False, "error": str(e)}


# Tool definitions for Ollama function calling
BROWSER_TOOLS = {
    "browser_initialize": {
        "description": "Initialize the browser with persistent profile",
        "parameters": {
            "type": "object",
            "properties": {
                "headless": {"type": "boolean", "description": "Run headless", "default": False},
                "user_data_dir": {"type": "string", "description": "Custom profile directory"}
            }
        }
    },
    "browser_navigate": {
        "description": "Navigate to a URL",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL to navigate to"},
                "wait_until": {"type": "string", "description": "Wait condition", "default": "networkidle"}
            },
            "required": ["url"]
        }
    },
    "browser_click": {
        "description": "Click an element",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string", "description": "CSS selector"},
                "wait_for_navigation": {"type": "boolean", "default": False}
            },
            "required": ["selector"]
        }
    },
    "browser_fill": {
        "description": "Fill an input field",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string", "description": "CSS selector"},
                "value": {"type": "string", "description": "Value to fill"}
            },
            "required": ["selector", "value"]
        }
    },
    "browser_wait_for_selector": {
        "description": "Wait for element to appear",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string", "description": "CSS selector"},
                "timeout": {"type": "integer", "default": 10000}
            },
            "required": ["selector"]
        }
    },
    "browser_get_text": {
        "description": "Get text content of element",
        "parameters": {
            "type": "object",
            "properties": {
                "selector": {"type": "string", "description": "CSS selector"}
            },
            "required": ["selector"]
        }
    },
    "browser_screenshot": {
        "description": "Take screenshot",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Save path"},
                "full_page": {"type": "boolean", "default": False}
            },
            "required": ["path"]
        }
    },
    "browser_evaluate": {
        "description": "Execute JavaScript in page",
        "parameters": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "JavaScript code"}
            },
            "required": ["script"]
        }
    },
    "youtube_search": {
        "description": "Search YouTube for videos",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"}
            },
            "required": ["query"]
        }
    },
    "youtube_play_latest_video": {
        "description": "Play latest video from a channel",
        "parameters": {
            "type": "object",
            "properties": {
                "channel_handle": {"type": "string", "description": "Channel handle (e.g., MrBeast)"}
            },
            "required": ["channel_handle"]
        }
    },
    "youtube_play_video": {
        "description": "Play a specific YouTube video",
        "parameters": {
            "type": "object",
            "properties": {
                "video_url": {"type": "string", "description": "Full YouTube video URL"}
            },
            "required": ["video_url"]
        }
    },
    "youtube_get_video_info": {
        "description": "Get current video info",
        "parameters": {"type": "object", "properties": {}}
    },
    "youtube_play_pause": {
        "description": "Toggle play/pause",
        "parameters": {"type": "object", "properties": {}}
    },
    "youtube_set_volume": {
        "description": "Set YouTube volume (0-100)",
        "parameters": {
            "type": "object",
            "properties": {
                "level": {"type": "integer", "minimum": 0, "maximum": 100}
            },
            "required": ["level"]
        }
    },
    "youtube_fullscreen": {
        "description": "Toggle fullscreen",
        "parameters": {"type": "object", "properties": {}}
    },
    "browser_close": {
        "description": "Close browser",
        "parameters": {"type": "object", "properties": {}}
    }
}


# Global browser instance for tool execution
_browser_instance: Optional[BrowserAutomation] = None


def get_browser_instance(headless: bool = False) -> BrowserAutomation:
    """Get or create global browser instance."""
    global _browser_instance
    if _browser_instance is None:
        _browser_instance = BrowserAutomation(headless=headless)
    return _browser_instance


async def execute_browser_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a browser tool by name."""
    browser = get_browser_instance()

    tool_map = {
        "browser_initialize": lambda: browser.initialize(),
        "browser_navigate": lambda: browser.navigate(args["url"], args.get("wait_until", "networkidle")),
        "browser_click": lambda: browser.click(args["selector"], args.get("wait_for_navigation", False)),
        "browser_fill": lambda: browser.fill(args["selector"], args["value"]),
        "browser_wait_for_selector": lambda: browser.wait_for_selector(args["selector"], args.get("timeout", 10000)),
        "browser_get_text": lambda: browser.get_text(args["selector"]),
        "browser_screenshot": lambda: browser.screenshot(args["path"], args.get("full_page", False)),
        "browser_evaluate": lambda: browser.evaluate(args["script"]),
        "youtube_search": lambda: browser.youtube_search(args["query"]),
        "youtube_play_latest_video": lambda: browser.youtube_play_latest_video(args["channel_handle"]),
        "youtube_play_video": lambda: browser.youtube_play_video(args["video_url"]),
        "youtube_get_video_info": lambda: browser.youtube_get_video_info(),
        "youtube_play_pause": lambda: browser.youtube_play_pause(),
        "youtube_set_volume": lambda: browser.youtube_set_volume(args["level"]),
        "youtube_fullscreen": lambda: browser.youtube_fullscreen(),
        "browser_close": lambda: browser.close(),
    }

    if name not in tool_map:
        return {"success": False, "error": f"Unknown browser tool: {name}"}

    try:
        return await tool_map[name]()
    except Exception as e:
        return {"success": False, "error": str(e)}