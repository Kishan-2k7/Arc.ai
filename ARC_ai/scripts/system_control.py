import subprocess
import os
import shutil
import json
import re
from pathlib import Path
from typing import Optional, Dict, Any, List


def run_powershell(command: str, elevated: bool = False) -> Dict[str, Any]:
    """Run a PowerShell command and return structured result."""
    prefix = "Start-Process powershell -Verb RunAs -Wait -ArgumentList " if elevated else ""
    if elevated:
        full_cmd = f'Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile", "-Command", "{command}"'
    else:
        full_cmd = f'powershell -NoProfile -Command "{command}"'

    try:
        result = subprocess.run(
            full_cmd, shell=True, capture_output=True, text=True, timeout=30
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "stdout": "", "stderr": "Command timed out", "returncode": -1}
    except Exception as e:
        return {"success": False, "stdout": "", "stderr": str(e), "returncode": -1}


def connect_wifi(ssid: str, password: str) -> Dict[str, Any]:
    """Connect to a WiFi network using netsh wlan with XML profile."""
    xml_content = f"""<?xml version="1.0"?>
<WLANProfile xmlns="http://www.microsoft.com/networking/WLAN/profile/v1">
    <name>{ssid}</name>
    <SSIDConfig>
        <SSID>
            <hex>{ssid.encode('utf-8').hex()}</hex>
            <name>{ssid}</name>
        </SSID>
    </SSIDConfig>
    <connectionType>ESS</connectionType>
    <connectionMode>auto</connectionMode>
    <MSM>
        <security>
            <authEncryption>
                <authentication>WPA2PSK</authentication>
                <encryption>AES</encryption>
                <useOneX>false</useOneX>
            </authEncryption>
            <sharedKey>
                <keyType>passPhrase</keyType>
                <protected>false</protected>
                <keyMaterial>{password}</keyMaterial>
            </sharedKey>
        </security>
    </MSM>
</WLANProfile>"""

    profile_path = os.path.join(os.environ.get('TEMP', 'C:\\temp'), f"wifi_{ssid}.xml")
    os.makedirs(os.path.dirname(profile_path), exist_ok=True)

    with open(profile_path, 'w') as f:
        f.write(xml_content)

    add_result = run_powershell(f'netsh wlan add profile filename="{profile_path}" key=clear')
    if not add_result["success"]:
        return {"success": False, "error": f"Failed to add profile: {add_result['stderr']}"}

    connect_result = run_powershell(f'netsh wlan connect name="{ssid}"')
    if not connect_result["success"]:
        return {"success": False, "error": f"Failed to connect: {connect_result['stderr']}"}

    verify_result = run_powershell('netsh wlan show interfaces')

    try:
        os.remove(profile_path)
    except:
        pass

    return {
        "success": True,
        "message": f"Connected to {ssid}",
        "verify": verify_result["stdout"]
    }


def get_wifi_profiles() -> List[str]:
    """Get list of saved WiFi profiles."""
    result = run_powershell('netsh wlan show profiles')
    profiles = []
    if result["success"]:
        for line in result["stdout"].split('\n'):
            if "All User Profile" in line:
                profile_name = line.split(":")[-1].strip()
                profiles.append(profile_name)
    return profiles


def disconnect_wifi(ssid: str) -> Dict[str, Any]:
    """Disconnect from a WiFi network."""
    result = run_powershell(f'netsh wlan disconnect name="{ssid}"')
    return {"success": result["success"], "message": result["stdout"] or result["stderr"]}


def list_files(path: str, pattern: str = "*") -> Dict[str, Any]:
    """List files in a directory."""
    try:
        p = Path(path)
        if not p.exists():
            return {"success": False, "error": f"Path does not exist: {path}"}
        files = [str(f) for f in p.glob(pattern)]
        return {"success": True, "files": files}
    except Exception as e:
        return {"success": False, "error": str(e)}


def read_file(path: str) -> Dict[str, Any]:
    """Read file contents."""
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
        return {"success": True, "content": content}
    except Exception as e:
        return {"success": False, "error": str(e)}


def write_file(path: str, content: str) -> Dict[str, Any]:
    """Write content to a file."""
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        return {"success": True, "message": f"Written to {path}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


def open_notepad(content: str = "", save_path: Optional[str] = None) -> Dict[str, Any]:
    """Open Notepad with optional content and save path."""
    import tempfile

    if save_path:
        result = write_file(save_path, content)
        if not result["success"]:
            return result
        run_powershell(f'Start-Process notepad.exe "{save_path}"')
        return {"success": True, "message": f"Opened {save_path} in Notepad"}
    else:
        tmp = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8')
        tmp.write(content)
        tmp.close()
        run_powershell(f'Start-Process notepad.exe "{tmp.name}"')
        return {"success": True, "message": f"Opened temporary file in Notepad", "temp_file": tmp.name}


def get_processes(name_filter: Optional[str] = None) -> Dict[str, Any]:
    """Get running processes."""
    cmd = 'Get-Process | Select-Object Id, ProcessName, CPU, WS | ConvertTo-Json'
    if name_filter:
        cmd = f'Get-Process -Name "*{name_filter}*" | Select-Object Id, ProcessName, CPU, WS | ConvertTo-Json'
    result = run_powershell(cmd)
    if result["success"]:
        try:
            processes = json.loads(result["stdout"])
            if not isinstance(processes, list):
                processes = [processes]
            return {"success": True, "processes": processes}
        except:
            return {"success": True, "processes": []}
    return {"success": False, "error": result["stderr"]}


def start_process(executable: str, arguments: str = "") -> Dict[str, Any]:
    """Start a new process."""
    cmd = f'Start-Process "{executable}"'
    if arguments:
        cmd += f' -ArgumentList "{arguments}"'
    result = run_powershell(cmd)
    return {"success": result["success"], "message": result["stdout"] or result["stderr"]}


def stop_process(process_name: str) -> Dict[str, Any]:
    """Stop processes by name."""
    result = run_powershell(f'Stop-Process -Name "{process_name}" -Force -ErrorAction SilentlyContinue')
    return {"success": result["success"], "message": result["stdout"] or result["stderr"]}


def set_volume(level: int) -> Dict[str, Any]:
    """Set system volume (0-100)."""
    level = max(0, min(100, level))
    result = run_powershell(f'(New-Object -ComObject WScript.Shell).SendKeys([char]174)')  # Volume down
    for _ in range(level // 2):
        run_powershell(f'(New-Object -ComObject WScript.Shell).SendKeys([char]175)')  # Volume up
    return {"success": True, "message": f"Volume set to {level}"}


TOOLS = {
    "connect_wifi": {
        "description": "Connect to a WiFi network",
        "parameters": {
            "type": "object",
            "properties": {
                "ssid": {"type": "string", "description": "WiFi network name"},
                "password": {"type": "string", "description": "WiFi password"}
            },
            "required": ["ssid", "password"]
        }
    },
    "get_wifi_profiles": {
        "description": "List saved WiFi profiles",
        "parameters": {"type": "object", "properties": {}}
    },
    "disconnect_wifi": {
        "description": "Disconnect from a WiFi network",
        "parameters": {
            "type": "object",
            "properties": {
                "ssid": {"type": "string", "description": "WiFi network name"}
            },
            "required": ["ssid"]
        }
    },
    "list_files": {
        "description": "List files in a directory",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory path"},
                "pattern": {"type": "string", "description": "Glob pattern", "default": "*"}
            },
            "required": ["path"]
        }
    },
    "read_file": {
        "description": "Read file contents",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path"}
            },
            "required": ["path"]
        }
    },
    "write_file": {
        "description": "Write content to a file",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path"},
                "content": {"type": "string", "description": "Content to write"}
            },
            "required": ["path", "content"]
        }
    },
    "open_notepad": {
        "description": "Open Notepad with optional content and save path",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "Initial content", "default": ""},
                "save_path": {"type": "string", "description": "Path to save file", "default": ""}
            }
        }
    },
    "get_processes": {
        "description": "Get running processes",
        "parameters": {
            "type": "object",
            "properties": {
                "name_filter": {"type": "string", "description": "Filter by process name"}
            }
        }
    },
    "start_process": {
        "description": "Start a new process",
        "parameters": {
            "type": "object",
            "properties": {
                "executable": {"type": "string", "description": "Executable path"},
                "arguments": {"type": "string", "description": "Command line arguments", "default": ""}
            },
            "required": ["executable"]
        }
    },
    "stop_process": {
        "description": "Stop processes by name",
        "parameters": {
            "type": "object",
            "properties": {
                "process_name": {"type": "string", "description": "Process name to stop"}
            },
            "required": ["process_name"]
        }
    },
    "set_volume": {
        "description": "Set system volume (0-100)",
        "parameters": {
            "type": "object",
            "properties": {
                "level": {"type": "integer", "description": "Volume level 0-100", "minimum": 0, "maximum": 100}
            },
            "required": ["level"]
        }
    }
}


def execute_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Execute a tool by name with arguments."""
    if name not in TOOLS:
        return {"success": False, "error": f"Unknown tool: {name}"}
    func = globals().get(name)
    if not func:
        return {"success": False, "error": f"Tool function not found: {name}"}
    return func(**args)