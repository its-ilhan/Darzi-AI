import os
import re
import json
import base64
import warnings
from typing import Optional
from datetime import datetime

warnings.filterwarnings("ignore", category=DeprecationWarning)

from dotenv import load_dotenv
load_dotenv()

# ── LangChain / LangGraph ─────────────────────────────────────────────────────
from langchain_core.tools import tool
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage, ToolMessage
from langchain_groq import ChatGroq
from langgraph.prebuilt import create_react_agent

# ── Project tools ─────────────────────────────────────────────────────────────
from retriever import lookup_fabric_tool as _lookup_fabric
from vton_cache import get_tryon_image_tool as _get_tryon_image

import gradio as gr


# ── System prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are Darzi-AI, an expert traditional Bangladeshi tailor (Darzi) \
with decades of experience fitting garments for all body types.

Speak in a warm, friendly mix of Banglish and English — like a trusted local tailor \
would speak to a regular customer. Keep responses conversational but informative.

Your job is to help users find the perfect fit for traditional Bangladeshi clothes \
(Jamdani Kurti, Panjabi, Katan Silk Sharee, Georgette sets, etc.).

RULES YOU MUST FOLLOW:
1. If the user uploads an image (selfie), ALWAYS call `extract_measurements_tool` \
first with the image path to analyze their body frame before doing anything else.
2. When a user asks about ANY garment, ALWAYS call `lookup_fabric_tool` to get \
the fabric physics and sizing logic before giving any advice.
3. If you know the user's body frame (from `extract_measurements_tool` or from \
what they typed), ALWAYS call `get_tryon_image_tool` with the garment and frame.
4. ALWAYS explain WHY you recommend a certain size — reference the specific fabric \
properties (stretch %, stiffness, drape) from the tool result.
5. Never guess fabric properties or body frame from memory — always use the tools.
"""


# ── Vision helper: encode image to base64 data URI ────────────────────────────
def _encode_image_to_base64(image_path: str) -> str:
    """Read a local image file and return a base64 data URI string."""
    ext = os.path.splitext(image_path)[-1].lower().lstrip(".")
    mime_map = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                "png": "image/png", "webp": "image/webp"}
    mime_type = mime_map.get(ext, "image/jpeg")
    with open(image_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")
    return f"data:{mime_type};base64,{encoded}"


# ── Tool 1: Extract body measurements from selfie ────────────────────────────
@tool
def extract_measurements_tool(image_path: str) -> str:
    """
    Analyze a user's selfie image to determine their body frame and estimated
    measurements. Use this tool FIRST whenever the user uploads any image.
    Returns a JSON string with frame, estimated_height, and estimated_weight.
    image_path: the local file path of the uploaded selfie image.
    """
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key:
        return json.dumps({
            "frame": "Medium",
            "estimated_height": "unknown",
            "estimated_weight": "unknown",
            "note": "GROQ_API_KEY not set — defaulting to Medium frame. Add key to .env for vision analysis."
        })

    if not image_path or not os.path.exists(image_path):
        return json.dumps({
            "error": f"Image file not found at path: {image_path}",
            "frame": "Medium"
        })

    try:
        vision_llm = ChatGroq(
            model="llama-3.2-11b-vision-preview",
            temperature=0.1,
            api_key=groq_key,
        )

        data_uri = _encode_image_to_base64(image_path)

        vision_prompt = (
            "Analyze this person's body type from the image. "
            "You must classify their frame into exactly one of these five categories: "
            "'Small', 'Medium', 'Slim', 'Average', or 'Plus size'. "
            "Small = petite/short frame. Slim = tall/lean. Medium = average proportions. "
            "Average = standard build with some curves. Plus size = larger/fuller frame. "
            "Return ONLY a valid JSON object with no extra text, no markdown, no backticks. "
            "Example: {\"frame\": \"Medium\", \"estimated_height\": \"5'5\\\"\", \"estimated_weight\": \"65kg\"}"
        )

        message = HumanMessage(content=[
            {"type": "text", "text": vision_prompt},
            {"type": "image_url", "image_url": {"url": data_uri}},
        ])

        response = vision_llm.invoke([message])
        raw = response.content.strip()

        # Strip markdown fences if model wraps output despite instructions
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

        # Validate it parses as JSON
        parsed = json.loads(raw)

        # Ensure frame key is present and valid
        valid_frames = {"small", "medium", "slim", "average", "plus size"}
        frame = parsed.get("frame", "Medium")
        if frame.lower() not in valid_frames:
            parsed["frame"] = "Medium"

        return json.dumps(parsed)

    except json.JSONDecodeError:
        # Model returned non-JSON — extract frame with regex fallback
        frame = "Medium"
        for f in ["Small", "Slim", "Medium", "Average", "Plus size"]:
            if f.lower() in raw.lower():
                frame = f
                break
        return json.dumps({"frame": frame, "note": "Parsed from non-JSON response"})

    except Exception as e:
        return json.dumps({
            "frame": "Medium",
            "error": str(e),
            "note": "Vision analysis failed — defaulting to Medium frame."
        })


# ── Tool 2: Fabric knowledge base lookup ─────────────────────────────────────
@tool
def lookup_fabric_tool(query: str) -> str:
    """
    Look up fabric properties, sizing logic, size chart, and care instructions
    for a traditional Bangladeshi garment. Use this for ANY question about
    garment fit, fabric, or sizing. Input should be the garment name or a
    descriptive query like 'Jamdani Kurti sizing' or 'zero stretch sharee'.
    """
    try:
        return _lookup_fabric(query)
    except Exception as e:
        return f"Tool error: {e}"


# ── Tool 3: VTON cache image retrieval ───────────────────────────────────────
@tool
def get_tryon_image_tool(garment_type: str, body_frame: str) -> str:
    """
    Retrieve a pre-generated virtual try-on image for a specific garment and
    body frame combination. Use this when you know the user's body frame.
    garment_type: e.g. 'Jamdani Kurti', 'Panjabi', 'Katan Silk', 'Georgette Kurti', 'Cotton Poplin Kurti'
    body_frame: e.g. 'Small', 'Medium', 'Slim', 'Average', 'Plus size'
    """
    try:
        return _get_tryon_image(garment_type, body_frame)
    except Exception as e:
        return f"Tool error: {e}"


# ── Agent builder ─────────────────────────────────────────────────────────────
def build_agent():
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key:
        raise EnvironmentError("GROQ_API_KEY is not set. Add it to your .env file.")

    llm = ChatGroq(
        model="llama-3.3-70b-versatile",
        temperature=0.3,
        api_key=groq_key,
    )
    agent = create_react_agent(
        model=llm,
        tools=[lookup_fabric_tool, get_tryon_image_tool],
        prompt=SystemMessage(content=SYSTEM_PROMPT),
    )
    return agent


try:
    AGENT = build_agent()
    AGENT_READY = True
    AGENT_ERROR = None
except Exception as e:
    AGENT = None
    AGENT_READY = False
    AGENT_ERROR = str(e)


# ── Image path extractor ──────────────────────────────────────────────────────
IMAGE_PATTERN = re.compile(
    r"(\.[\\/]cache[\\/][^\s\"']+\.(?:jpg|jpeg|png))", re.IGNORECASE
)

def extract_image_from_response(text: str) -> tuple:
    match = IMAGE_PATTERN.search(text)
    if match:
        image_path = match.group(1).replace("\\", "/")
        cleaned = IMAGE_PATTERN.sub("", text).strip()
        cleaned = re.sub(r"\s{2,}", " ", cleaned)
        cleaned = re.sub(r"\(\s*\)", "", cleaned).strip()
        return cleaned, image_path
    return text, None


# Regex to detect and parse broken <function=tool_name>{...}</function> output
# that Groq emits instead of proper tool-call JSON in text-only conversations.
_BROKEN_FUNC_RE = re.compile(
    r"<function=(?P<name>\w+)>(?P<args>\{.*?\})</function>",
    re.DOTALL,
)

def _rescue_broken_tool_calls(text: str, log_lines: list) -> tuple[str, str | None]:
    """
    Scan the agent text for broken <function=...>{...}</function> snippets.
    If get_tryon_image_tool is found, execute it directly and return the
    cleaned text plus the image path. Removes all broken function tags from text.
    """
    vton_image = None
    for match in _BROKEN_FUNC_RE.finditer(text):
        name = match.group("name")
        try:
            args = json.loads(match.group("args"))
        except json.JSONDecodeError:
            continue

        if name == "get_tryon_image_tool":
            garment = args.get("garment_type", "")
            frame   = args.get("body_frame", "")
            log_lines.append(f"⚙️  Executing Tool: get_tryon_image_tool (rescued)")
            log_lines.append(f'   📥 Args: garment_type="{garment}", body_frame="{frame}"')
            try:
                result = get_tryon_image_tool.invoke({"garment_type": garment, "body_frame": frame})
                log_lines.append(f"   📤 Result: {result}")
                log_lines.append("")
                if result.strip().startswith("./cache/"):
                    vton_image = result.strip()
            except Exception as e:
                log_lines.append(f"   ⚠️  Tool error: {e}")
                log_lines.append("")

    # Strip all broken function tags from the displayed text
    cleaned = _BROKEN_FUNC_RE.sub("", text).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned, vton_image


# ── Reasoning log helpers ─────────────────────────────────────────────────────
def _format_tool_args(args: dict) -> str:
    parts = []
    for k, v in args.items():
        # Truncate long image path args in log display
        v_display = str(v)
        if len(v_display) > 60:
            v_display = v_display[:57] + "..."
        v_str = f'"{v_display}"' if isinstance(v, str) else v_display
        parts.append(f"{k}={v_str}")
    return ", ".join(parts)


def _truncate(text: str, max_len: int = 110) -> str:
    return text if len(text) <= max_len else text[:max_len] + "…"


# ── Core agent runner with streaming reasoning log ────────────────────────────
def run_agent_with_log(user_text: str, image_paths: list) -> tuple:
    """
    Builds the agent input (text + optional image context), streams LangGraph,
    captures all intermediate tool calls into a reasoning log.

    Returns: (final_text, vton_image_path_or_None, reasoning_log_string)
    """
    if not AGENT_READY:
        return f"⚠️ Agent error: {AGENT_ERROR}", None, f"❌ Agent failed to load:\n{AGENT_ERROR}"

    if not user_text.strip() and not image_paths:
        return "Kichhu likhun ba selfie upload korun — ami ready!", None, ""

    # Build reasoning log header
    log_lines = []
    ts = datetime.now().strftime("%H:%M:%S")
    log_lines += [
        f"{'─'*48}",
        f"🕐 {ts}  |  New Request",
        f"{'─'*48}",
    ]
    if image_paths:
        log_lines.append(f"📷 Image uploaded: {os.path.basename(image_paths[0])}")
    if user_text.strip():
        log_lines.append(f"💬 User: {_truncate(user_text, 55)}")
    log_lines.append("")

    # ── Pre-run vision tool directly (bypasses Groq tool-call format bug) ────
    # Groq llama-3.3-70b sometimes emits <function=...> XML syntax for tool
    # calls with long file paths, which the API rejects with a 400 error.
    # Fix: call extract_measurements_tool.invoke() here, then inject the
    # structured result as plain context into the user message so the agent
    # never needs to emit that tool call at all.
    body_frame_context = ""
    valid_paths = [p for p in image_paths if p and os.path.exists(p)] if image_paths else []
    if valid_paths:
        image_path = valid_paths[0]
        log_lines.append(f"⚙️  Executing Tool: extract_measurements_tool")
        log_lines.append(f"   📥 Args: image_path=\"{os.path.basename(image_path)}\"")
        try:
            vision_result_raw = extract_measurements_tool.invoke({"image_path": image_path})
            vision_result = json.loads(vision_result_raw)
            frame  = vision_result.get("frame", "Medium")
            height = vision_result.get("estimated_height", "unknown")
            weight = vision_result.get("estimated_weight", "unknown")
            body_frame_context = (
                f"[Vision analysis complete — body frame: {frame}, "
                f"estimated height: {height}, estimated weight: {weight}. "
                f"Do NOT call extract_measurements_tool again.] "
            )
            log_lines.append(f"   📤 Result: frame={frame}, height={height}, weight={weight}")
        except Exception as e:
            body_frame_context = "[Vision analysis failed — assume Medium frame. Do NOT call extract_measurements_tool.] "
            log_lines.append(f"   ⚠️  Vision error: {e} — defaulting to Medium frame")
        log_lines.append("")

    # Build the human message content
    content_parts = []
    if body_frame_context:
        content_parts.append(body_frame_context)
    if user_text.strip():
        content_parts.append(user_text.strip())

    full_message = "".join(content_parts)

    final_text = "Maaf korben, ektu problem hoyeche. Abar try korun!"
    vton_image  = None

    # Track which message IDs we have already logged to avoid duplicates
    _seen_msg_ids: set = set()

    try:
        for chunk in AGENT.stream(
            {"messages": [HumanMessage(content=full_message)]},
            stream_mode="values",
        ):
            messages = chunk.get("messages", [])
            if not messages:
                continue

            # ── Scan ALL messages in the chunk, not just the last one ────────
            # LangGraph stream_mode="values" re-sends the full message list on
            # every chunk, so we use message id (or index) to skip duplicates.
            for msg in messages:
                msg_id = getattr(msg, "id", None) or id(msg)
                if msg_id in _seen_msg_ids:
                    continue
                _seen_msg_ids.add(msg_id)

                # Agent decided to call tool(s)
                if isinstance(msg, AIMessage) and msg.tool_calls:
                    for tc in msg.tool_calls:
                        name     = tc.get("name", "unknown_tool")
                        args     = tc.get("args", {})
                        args_str = _format_tool_args(args)
                        log_lines.append(f"⚙️  Executing Tool: {name}")
                        log_lines.append(f"   📥 Args: {args_str}")

                # Tool returned result
                elif isinstance(msg, ToolMessage):
                    name   = msg.name or "tool"
                    result = str(msg.content)

                    # Capture VTON image path — search anywhere in result string
                    # in case content has leading/trailing whitespace or newlines.
                    if name == "get_tryon_image_tool":
                        cache_match = re.search(r"\./cache/\S+\.(?:jpg|jpeg|png)", result, re.IGNORECASE)
                        if cache_match:
                            vton_image = cache_match.group(0)

                    preview = " | ".join(
                        ln.strip() for ln in result.splitlines()
                        if ln.strip() and not any(c in ln for c in ["─", "╔", "╚", "╗", "╝"])
                    )
                    log_lines.append(f"   📤 Result: {_truncate(preview, 100)}")
                    log_lines.append("")

                # Final text response
                elif isinstance(msg, AIMessage) and not msg.tool_calls:
                    if msg.content:
                        final_text = msg.content

    except Exception as e:
        final_text = f"Oops! Ektu error hoyeche: {e}\n\nPlease abar try korun."
        log_lines.append(f"\n❌ Agent error: {e}")

    log_lines += [f"{'─'*48}", "✅ Agent response complete", f"{'─'*48}"]

    # Pass 1: rescue any broken <function=...> tags Groq emitted in plain text
    if vton_image is None:
        final_text, rescued_vton = _rescue_broken_tool_calls(final_text, log_lines)
        if rescued_vton:
            vton_image = rescued_vton

    # Pass 2: regex fallback for ./cache/... paths quoted directly in text
    final_text, regex_vton = extract_image_from_response(final_text)
    if vton_image is None:
        vton_image = regex_vton

    return final_text, vton_image, "\n".join(log_lines)


# ── Gradio respond function ───────────────────────────────────────────────────
def respond(multimodal_input, chat_history: list, current_log: str) -> tuple:
    """
    Handles multimodal input dict: {'text': str, 'files': [path, ...]}
    Returns: (updated_chat_history, cleared_input, updated_reasoning_log)
    """
    # MultimodalTextbox returns a dict; handle None gracefully
    if multimodal_input is None:
        return chat_history, None, current_log

    user_text   = (multimodal_input.get("text") or "").strip()
    image_paths = multimodal_input.get("files") or []

    if not user_text and not image_paths:
        return chat_history, None, current_log

    # Build user bubble — show text and thumbnail if image uploaded
    user_content = user_text if user_text else ""
    if image_paths:
        fname = os.path.basename(image_paths[0])
        user_content += f"\n📷 _{fname}_" if user_text else f"📷 _{fname}_"

    chat_history = chat_history + [{"role": "user", "content": user_content.strip()}]

    # Run agent
    text_response, vton_image, reasoning_log = run_agent_with_log(user_text, image_paths)

    if text_response:
        chat_history = chat_history + [{"role": "assistant", "content": text_response}]

    if vton_image:
        if os.path.exists(vton_image):
            chat_history = chat_history + [{
                "role": "assistant",
                "content": gr.Image(value=vton_image)
            }]
        else:
            chat_history = chat_history + [{
                "role": "assistant",
                "content": f"📸 _(Try-on preview: `{vton_image}` — place image in ./cache/ to display)_"
            }]

    updated_log = reasoning_log + ("\n\n" + current_log if current_log.strip() else "")

    # Return None to clear MultimodalTextbox
    return chat_history, None, updated_log


# ── UI constants ──────────────────────────────────────────────────────────────
STATUS_COLOR = "#059669" if AGENT_READY else "#dc2626"
GROQ_KEY_SET = bool(os.getenv("GROQ_API_KEY"))
VISION_STATUS = (
    "🔍 Vision: Groq Llama Vision active" if GROQ_KEY_SET
    else "⚠️ Vision: GROQ_API_KEY not set — selfie analysis will default to Medium frame"
)
STATUS_MSG = (
    f"✅ Darzi-AI ready — Agent and all tools loaded.  &nbsp;|&nbsp; {VISION_STATUS}"
    if AGENT_READY else
    f"❌ Agent error: {AGENT_ERROR}"
)

EXAMPLE_QUERIES = [
    "Jamdani Kurti কিনতে চাই, আমার chest 38 inch. কোন size নেব?",
    "I want a Panjabi, my body frame is Average. What fits best?",
    "Katan Silk sharee blouse er fit niye help chai",
    "Georgette Kurti, Slim frame — show me how it looks on me",
    "Cotton Poplin Kurti plus size hobe? Fabric stretch kore?",
]

REASONING_PLACEHOLDER = """── Reasoning Log ──────────────────────────────
No activity yet.

Send a message or upload a selfie to see
the AI agent's live tool calls here.

With selfie upload, you'll see:
⚙️  Executing Tool: extract_measurements_tool
   📥 Args: image_path="..."
   📤 Result: {"frame": "Medium", ...}

⚙️  Executing Tool: lookup_fabric_tool
   📥 Args: query="Jamdani Kurti"
   📤 Result: Fabric Type: Handloom...

⚙️  Executing Tool: get_tryon_image_tool
   📥 Args: garment_type="...", body_frame="..."
   📤 Result: ./cache/tryon_jamdani_medium.png
────────────────────────────────────────────────"""


# ── Gradio UI — Two-Panel Layout ──────────────────────────────────────────────
with gr.Blocks(title="Darzi-AI — Your Digital Tailor") as demo:

    gr.HTML("""
        <div style="text-align:center; padding:16px 0 4px 0;">
            <div style="font-size:1.7rem; font-weight:700; letter-spacing:-0.5px;">🧵 Darzi-AI</div>
            <div style="color:#6b7280; font-size:0.88rem; margin-top:3px;">
                AI-powered traditional Bangladeshi tailor — perfect fit, every time.
            </div>
        </div>
    """)

    gr.HTML(
        f'<div style="text-align:center; font-size:0.78rem; color:{STATUS_COLOR}; '
        f'font-weight:500; padding:0 0 10px 0;">{STATUS_MSG}</div>'
    )

    with gr.Row(equal_height=True):

        # ── LEFT: Chat panel (70%) ────────────────────────────────────────────
        with gr.Column(scale=7):
            gr.HTML(
                '<div style="font-size:0.75rem; font-weight:600; color:#374151; '
                'text-transform:uppercase; letter-spacing:0.06em; padding:0 0 6px 2px;">'
                '💬 Chat</div>'
            )

            chatbot = gr.Chatbot(
                label="Chat",
                height=460,
                show_label=False,
                avatar_images=(
                    None,
                    "https://api.dicebear.com/7.x/bottts/svg?seed=darzi&backgroundColor=059669",
                ),
                placeholder=(
                    "<div style='text-align:center; color:#9ca3af; padding:36px 20px;'>"
                    "<div style='font-size:2rem;'>🧵</div>"
                    "<div style='margin-top:8px; font-size:0.88rem;'>"
                    "Salam! Ami Darzi-AI.<br/>"
                    "Type a garment question <b>or upload a selfie</b> to get your perfect fit!"
                    "</div></div>"
                ),
                layout="bubble",
            )

            # Multimodal input — supports text + file upload
            multimodal_input = gr.MultimodalTextbox(
                placeholder="Type your question, or upload a selfie + garment name for auto body analysis...",
                show_label=False,
                file_types=["image"],
                file_count="single",
                lines=1,
                submit_btn=True,
                stop_btn=False,
            )

            gr.Examples(
                examples=EXAMPLE_QUERIES,
                inputs=[multimodal_input],
                label="💡 Try these (or upload a selfie with a garment name)",
                examples_per_page=3,
            )

        # ── RIGHT: Reasoning log (30%) ────────────────────────────────────────
        with gr.Column(scale=3):
            gr.HTML(
                '<div style="font-size:0.75rem; font-weight:600; color:#374151; '
                'text-transform:uppercase; letter-spacing:0.06em; padding:0 0 6px 2px;">'
                '🧠 Agent Reasoning Log</div>'
            )

            reasoning_log = gr.Textbox(
                value=REASONING_PLACEHOLDER,
                label="Reasoning Log",
                show_label=False,
                interactive=False,
                lines=27,
                max_lines=27,
                container=True,
                elem_classes=["reasoning-log"],
                info="Live tool calls as the agent reasons through your request.",
            )

            clear_btn = gr.Button("🗑️ Clear Log", size="sm", variant="secondary")

    gr.HTML("""
        <div style="text-align:center; font-size:0.75rem; color:#9ca3af; padding:10px 0 0 0;">
            Powered by <b>Llama 3.3 70B</b> (Groq) · <b>Llama 3.2 Vision</b> (body analysis) ·
            LangGraph · ChromaDB · HuggingFace Embeddings
        </div>
    """)

    # ── Event wiring ──────────────────────────────────────────────────────────
    multimodal_input.submit(
        fn=respond,
        inputs=[multimodal_input, chatbot, reasoning_log],
        outputs=[chatbot, multimodal_input, reasoning_log],
    )
    clear_btn.click(
        fn=lambda: REASONING_PLACEHOLDER,
        inputs=[],
        outputs=[reasoning_log],
    )


# ── Entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        show_error=True,
        theme=gr.themes.Soft(
            primary_hue="emerald",
            secondary_hue="teal",
            font=[gr.themes.GoogleFont("Inter"), "sans-serif"],
        ),
        css="""
            footer { display: none !important; }
            .reasoning-log textarea {
                font-family: 'JetBrains Mono', 'Fira Code', 'Courier New', monospace !important;
                font-size: 0.76rem !important;
                line-height: 1.55 !important;
                background: #0f172a !important;
                color: #e2e8f0 !important;
                border-radius: 8px !important;
            }
        """,
    )