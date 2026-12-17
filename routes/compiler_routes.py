from flask import Blueprint, current_app, jsonify, request

from services.ai_service import analyze_code
from services.code_runner import RunnerError, RunnerInputError, execute

compiler_bp = Blueprint("compiler", __name__)

LANGUAGES = {
    "python": "Python",
    "cpp": "C++",
    "c": "C",
    "java": "Java",
    "javascript": "JavaScript",
}


def _run(data):
    language = data.get("language")
    if not isinstance(language, str) or language not in LANGUAGES:
        raise RunnerInputError("Choose a supported programming language.")
    return execute(data.get("code"), LANGUAGES[language], data.get("input", ""))


def _limited_execution(execution):
    return {
        **execution,
        **{
            field: execution[field][:10000]
            for field in ("stdout", "stderr", "compile_output", "message")
        },
    }


@compiler_bp.post("/run-code")
def run_code():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Provide code, language, and input as JSON."), 400
    try:
        execution = _limited_execution(_run(data))
    except RunnerInputError as exc:
        return jsonify(error=str(exc)), 400
    except RunnerError as exc:
        return jsonify(error=str(exc)), 503

    return jsonify(
        stdout=execution["stdout"],
        stderr=execution["stderr"],
        compile_output=execution["compile_output"],
        status={"description": execution["runner_status"]},
        time=execution["time"],
        memory=execution["memory"],
    )


@compiler_bp.post("/analyze-code")
def analyze_code_submission():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Provide code, language, and input as JSON."), 400

    check_expected_output = data.get("check_expected_output", False)
    expected_output = data.get("expected_output", "")
    if not isinstance(check_expected_output, bool):
        return jsonify(error="Invalid expected-output setting."), 400
    if not isinstance(expected_output, str) or len(expected_output) > 10000:
        return jsonify(error="Expected output must be no more than 10,000 characters."), 400

    try:
        execution = _limited_execution(_run(data))
    except RunnerInputError as exc:
        return jsonify(error=str(exc)), 400
    except RunnerError as exc:
        return jsonify(error=str(exc)), 503

    is_correct = None
    if check_expected_output:
        is_correct = (
            execution["status"] == "Accepted"
            and execution["stdout"].strip() == expected_output.strip()
        )

    try:
        analysis = analyze_code(
            LANGUAGES[data["language"]],
            data["code"],
            data.get("input", ""),
            execution,
            expected_output if check_expected_output else None,
        )
    except Exception:
        current_app.logger.exception("Code analysis failed")
        return jsonify(
            error="The code ran, but AI analysis failed. Please try again.",
            execution=execution,
            correctness_checked=check_expected_output,
            is_correct=is_correct,
        ), 502

    return jsonify(
        execution=execution,
        correctness_checked=check_expected_output,
        is_correct=is_correct,
        analysis=analysis,
    )
