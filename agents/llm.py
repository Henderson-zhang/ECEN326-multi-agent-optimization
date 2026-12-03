"""LLM access for the planner and critic agents.

Two back ends, chosen with the LLM_PROVIDER environment variable:
  openai     (default when LLM_BASE_URL is set) any OpenAI-compatible endpoint, e.g. TAMU AI:
             LLM_BASE_URL=https://chat-api.tamu.ai/openai  LLM_API_KEY=<key>  AGENT_MODEL=<model id>
  anthropic  Claude API (ANTHROPIC_API_KEY), model claude-opus-5-5

Every call returns a JSON object matching a schema. Every request and response is appended to the run's
transcript so the TA can see exactly what each agent was told and answered (D8).
"""
import json, os, re, time

PROVIDER = os.environ.get("LLM_PROVIDER") or ("openai" if os.environ.get("LLM_BASE_URL") else "anthropic")
MODEL = os.environ.get("AGENT_MODEL") or ("claude-opus-5-5" if PROVIDER == "anthropic" else "")
EFFORT = os.environ.get("AGENT_EFFORT", "medium")

_client = None
_transcript = None
_json_mode = "schema"          # openai back end: "schema" -> "object" -> "prompt" if the endpoint rejects one
usage_total = {"input_tokens": 0, "output_tokens": 0, "calls": 0}


class QuotaExhausted(RuntimeError):
    """The provider's daily quota is used up; the run should stop and be resumed later."""


def set_transcript(path):
    global _transcript
    _transcript = path


def _parse(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)       # model wrapped the JSON in prose or a code fence
        if not m:
            raise
        return json.loads(m.group(0))


def _check(out, schema):
    missing = [k for k in schema.get("required", []) if k not in out]
    if missing:
        raise ValueError(f"response is missing {missing}")
    for k, sub in schema.get("properties", {}).items():
        if sub.get("type") == "object":
            _check(out[k], sub)


def _anthropic(system, user, schema, max_tokens):
    global _client
    import anthropic
    if _client is None:
        _client = anthropic.Anthropic()
    resp = _client.beta.messages.create(
        model=MODEL, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",          # on a policy decline the API retries on a fallback model
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"request declined ({resp.stop_details})")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("response hit max_tokens")
    text = next(b.text for b in resp.content if b.type == "text")
    return text, resp.model, resp.usage.input_tokens, resp.usage.output_tokens


def _openai(agent, system, user, schema, max_tokens):
    global _client, _json_mode
    import openai
    if _client is None:
        _client = openai.OpenAI(base_url=os.environ["LLM_BASE_URL"], api_key=os.environ["LLM_API_KEY"],
                                max_retries=1, timeout=150)
    if not MODEL:
        raise RuntimeError("set AGENT_MODEL to one of the endpoint's model ids")
    # Free tiers answer 503 ("high demand"), 429 or time out when a model is busy. Try the main model, then the
    # fallbacks in AGENT_MODEL_FALLBACKS, in rounds with growing pauses; the model that answered is logged.
    models = [MODEL] + [m for m in os.environ.get("AGENT_MODEL_FALLBACKS", "").split(",") if m.strip()]
    rounds = int(os.environ.get("AGENT_RETRY_ROUNDS", "8"))
    last = None
    for rnd in range(rounds):
        for m in models:
            # the main model gets three tries per round before a fallback is used
            for _ in range(3 if m == MODEL else 1):
                sys_msg = system
                kw = {}
                if _json_mode == "schema":
                    kw["response_format"] = {"type": "json_schema", "json_schema": {"name": agent, "schema": schema, "strict": True}}
                elif _json_mode == "object":
                    kw["response_format"] = {"type": "json_object"}
                if _json_mode != "schema":
                    sys_msg += ("\n\nAnswer with one JSON object only, no prose, matching this JSON schema:\n"
                                + json.dumps(schema))
                try:
                    resp = _client.chat.completions.create(
                        model=m, max_tokens=max_tokens,
                        messages=[{"role": "system", "content": sys_msg}, {"role": "user", "content": user}], **kw)
                    choice = resp.choices[0]
                    if choice.finish_reason == "length":
                        raise RuntimeError("response hit max_tokens")
                    u = resp.usage
                    return (choice.message.content, f"{m} ({resp.model})" if resp.model != m else m,
                            getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0))
                except openai.BadRequestError:
                    if _json_mode == "prompt":
                        raise
                    _json_mode = {"schema": "object", "object": "prompt"}[_json_mode]   # endpoint lacks that feature
                except openai.RateLimitError as e:
                    if "per day" in str(e.body) or "PerDay" in str(e.body):
                        # daily free-tier quota: retrying today cannot succeed; stop so the run can be resumed
                        raise QuotaExhausted(f"{m}: daily request quota used up (resets at midnight Pacific)")
                    last = f"{m}: RateLimitError"
                    print(f"    [{agent}] {last}, retrying", flush=True)
                    time.sleep(20)
                except (openai.InternalServerError, openai.APITimeoutError, openai.APIConnectionError) as e:
                    last = f"{m}: {type(e).__name__}"
                    print(f"    [{agent}] {last}, retrying", flush=True)
                    time.sleep(5)
        time.sleep(min(30 * (rnd + 1), 120))
    raise RuntimeError(f"{agent}: no model answered after {rounds} rounds (last: {last})")


def ask_json(agent, system, user, schema, max_tokens=16000):
    """Send one request; return the parsed JSON object the model produced (one retry on bad JSON)."""
    t0 = time.time()
    for attempt in range(2):
        if PROVIDER == "anthropic":
            text, model, tin, tout = _anthropic(system, user, schema, max_tokens)
        else:
            text, model, tin, tout = _openai(agent, system, user, schema, max_tokens)
        usage_total["input_tokens"] += tin or 0
        usage_total["output_tokens"] += tout or 0
        usage_total["calls"] += 1
        try:
            out = _parse(text)
            _check(out, schema)
            break
        except (json.JSONDecodeError, ValueError, KeyError, TypeError) as e:
            if attempt:
                raise RuntimeError(f"{agent}: no valid JSON after 2 tries: {e}\n{text[:500]}")
    if _transcript:
        with open(_transcript, "a", encoding="utf-8") as f:
            f.write(json.dumps({"agent": agent, "provider": PROVIDER, "model": model, "seconds": round(time.time() - t0, 1),
                                "input_tokens": tin, "output_tokens": tout,
                                "system": system, "user": user, "response": out}) + "\n")
    return out
