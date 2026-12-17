"""Judge0 client. Submitted code is sent only to the configured isolated runner."""
import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()

LANGUAGE_IDS = {"C": 50, "C++": 54, "Java": 62, "JavaScript": 63, "Python": 71}
STATUS_NAMES = {
    3: "Accepted", 4: "Wrong Answer", 5: "Time Limit Exceeded",
    6: "Compilation Error", 7: "Runtime Error", 8: "Internal Error",
    9: "Runtime Error", 10: "Runtime Error", 11: "Runtime Error",
    12: "Runtime Error", 13: "Runtime Error", 14: "Runtime Error",
}


class RunnerError(RuntimeError):
    pass


class RunnerInputError(ValueError):
    pass


def _settings():
    endpoint = (os.getenv("JUDGE0_API_URL") or "").strip().rstrip("/")
    if not endpoint:
        raise RunnerError("Code execution is not configured. Set JUDGE0_API_URL in .env to a secured Judge0 instance.")
    if not endpoint.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        raise RunnerError("JUDGE0_API_URL must use HTTPS unless it points to localhost.")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    token = (os.getenv("JUDGE0_API_KEY") or "").strip()
    if token:
        headers["X-Auth-Token"] = token
    return endpoint, headers


def configuration_error():
    try:
        _settings()
    except RunnerError as exc:
        return str(exc)
    return None


def execute(source_code, language, stdin=""):
    """Run one program with strict resource caps and bounded polling."""
    if language not in LANGUAGE_IDS:
        raise RunnerInputError("Choose a supported programming language.")
    if not isinstance(source_code, str) or not source_code.strip() or len(source_code) > 20000:
        raise RunnerInputError("Code must contain 1–20,000 characters.")
    if not isinstance(stdin, str) or len(stdin) > 10000:
        raise RunnerInputError("Input must be no more than 10,000 characters.")
    endpoint, headers = _settings()
    payload = {
        "language_id": LANGUAGE_IDS[language],
        "source_code": source_code,
        "stdin": stdin,
        "cpu_time_limit": 2,
        "cpu_extra_time": 1,
        "wall_time_limit": 5,
        "memory_limit": 131072,
        "stack_limit": 65536,
        "max_processes_and_or_threads": 30,
        "enable_network": False,
    }
    try:
        created = requests.post(
            f"{endpoint}/submissions?base64_encoded=false&wait=false",
            json=payload, headers=headers, timeout=(4, 10),
        )
        created.raise_for_status()
        token = created.json().get("token")
        if not token:
            raise RunnerError("The code runner did not return a submission token.")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            result = requests.get(
                f"{endpoint}/submissions/{token}?base64_encoded=false&fields=stdout,stderr,compile_output,message,status,time,memory",
                headers=headers, timeout=(4, 8),
            )
            result.raise_for_status()
            data = result.json()
            status = data.get("status") or {}
            status_id = status.get("id")
            if status_id not in (1, 2):
                return {
                    "status": STATUS_NAMES.get(status_id, "Internal Error"),
                    "runner_status": status.get("description", "Unknown"),
                    "stdout": data.get("stdout") or "",
                    "stderr": data.get("stderr") or "",
                    "compile_output": data.get("compile_output") or "",
                    "message": data.get("message") or "",
                    "time": float(data["time"]) if data.get("time") else None,
                    "memory": int(data["memory"]) if data.get("memory") else None,
                }
            time.sleep(0.35)
    except RunnerError:
        raise
    except requests.RequestException as exc:
        raise RunnerError("Could not reach the configured code runner. Check its URL and availability.") from exc
    except (ValueError, TypeError) as exc:
        raise RunnerError("The code runner returned an invalid response.") from exc
    raise RunnerError("The code runner did not finish within 15 seconds.")
