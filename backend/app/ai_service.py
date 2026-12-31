import json, os
from google import genai
from google.genai import types

def _client():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("AI_NOT_CONFIGURED: Add GEMINI_API_KEY to backend/.env")
    return genai.Client(api_key=key)

def _json_response(prompt):
    client = _client()
    primary = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    candidates = []
    for m in (primary, "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"):
        if m and m not in candidates:
            candidates.append(m)

    last_exc = None
    response = None
    for model_name in candidates:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
            )
            break
        except Exception as exc:
            last_exc = exc
            if any(code in str(exc) for code in ("503", "UNAVAILABLE", "429", "404", "NOT_FOUND")):
                continue
            raise
    if response is None:
        raise last_exc
    try:
        return json.loads(response.text)
    except Exception as exc:
        raise RuntimeError("AI returned an invalid structured response") from exc

def generate_procedure(requirement, department):
    prompt = f'''Create a practical, safe standard operating procedure draft.
Department: {department}
User requirement: {requirement}
Return JSON with keys title, category, purpose, scope, responsibilities (array of strings),
materials (array of strings), steps (array of objects with title, instruction, expected_result).
Do not invent company-specific policies or legal requirements. Mark assumptions in scope.
This is a draft requiring human review.'''
    data = _json_response(prompt)
    for key in ("title", "category", "purpose", "scope", "responsibilities", "materials", "steps"):
        if key not in data:
            raise RuntimeError(f"AI response missing required field: {key}")
    return data

def analyze_procedure(procedure):
    content = json.dumps(procedure, ensure_ascii=False)
    prompt = f'''Review this draft SOP for completeness and clarity. Do not claim legal/compliance certification.
Return JSON keys: overall_summary (string), missing_information (array), unclear_steps (array),
potential_risks (array), improvement_suggestions (array), quality_score (integer 0-100).
Procedure: {content}'''
    result = _json_response(prompt)
    result["quality_score"] = max(0, min(100, int(result.get("quality_score", 0))))
    return result
