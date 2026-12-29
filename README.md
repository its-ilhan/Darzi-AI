# Darzi-AI

[![Tests](https://github.com/its-ilhan/Darzi-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/its-ilhan/Darzi-AI/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-2b3a8c)
![FastAPI](https://img.shields.io/badge/FastAPI-2b3a8c)
![Gemini](https://img.shields.io/badge/Gemini-tool%20calling-2b3a8c)

**See clothes on yourself before you buy them, and know which size to get.**

### [Try the live demo](https://darzi-ai.onrender.com)
It runs on a free server that sleeps when nobody visits, so the first visit can take about a minute. The try-on there uses the test model, which only pastes the clothes on.

Darzi-AI adds three things to a clothing website:

- **Try it on**: the shopper adds a photo and sees themselves wearing the item.
- **Find my size**: the shopper enters their chest and waist and gets a size, with the reasons. It knows 20 Bangladeshi garments, from Panjabi to Jamdani, and how each fabric fits.
- **Ask Darzi**: a chat with a tailor who finds products and works out sizes, in English, Bangla or Banglish.

This repository includes a demo shop, Shutar Haat, that shows all three.

[![The demo shop](docs/shop.jpg)](https://darzi-ai.onrender.com)

| Ask Darzi | Find my size |
|---|---|
| ![The tailor chat](docs/chat.jpg) | ![Size advice](docs/size-advice.jpg) |

**Built with** Python, FastAPI, SQLite, Gemini tool calling, FASHN VTON v1.5 and plain JavaScript, with no front-end framework to build.

## Start it
On Windows, **double-click `start.bat`**. The first start takes a few minutes to set up. On any system:
```
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt      # Windows: .venv\Scripts\python
.venv/bin/python run.py
```

| Page | For |
|---|---|
| http://127.0.0.1:8080 | The demo shop |
| http://127.0.0.1:8080/studio | The brand's side: clothes, size charts, history, models and settings |

The first time you open the studio, you choose its password. Forgot it? Close the app, delete `data/studio_login.json` and choose a new one.

![The studio](docs/studio.jpg)

### Choose a try-on model
In **Studio → Settings → Try-on model**:

| Model | Cost | What it needs |
|---|---|---|
| **Test model** | Free | Nothing. It only pastes the clothing photo on, to try the app |
| **FASHN VTON v1.5** | Free | The notebook in `kaggle/` must be running. Paste its link and key. Slower, about 75 seconds a picture on a T4 GPU |
| **Gemini** (`gemini-nano-banana-3`) | Paid per picture | A Gemini key and billing turned on at Google. No server to keep running |

Why these: FASHN is open source under Apache-2.0, made for clothes, and costs nothing to run, which suits development. Gemini needs no GPU of your own, which suits a live shop. The app treats them the same, so switching is one click.

A paid model stops at 50 pictures a day (`PAID_PICTURES_PER_DAY`), so a busy day can't cause a surprise bill.

### Turn on the AI in the chat
Get a free key from [Google AI Studio](https://aistudio.google.com) (**Get API key**, no card needed). Then either paste it in **Studio → Settings → Tailor chat**, or put it in `.env` and restart:
```
GEMINI_API_KEY=your-key
```
Without a key, or when the free limit runs out, the chat gives simple built-in replies. Never commit the key: `.env` and `data/` are already in `.gitignore`.

## Put it on a real shop
```html
<script src="https://YOUR-DARZI-SERVER/static/widget/darzi.js" defer></script>
<button data-darzi-try="ITEM_ID">Try it on</button>
<button data-darzi-size="ITEM_ID">Find my size</button>
```
The chat bubble appears by itself. Add `data-chat="off"` to the script line to leave it out. Add the shop's address to `ALLOWED_SITES` in `.env`. Other websites are refused.

## How it works
```mermaid
flowchart LR
    W["Shop page + widget"] -->|/api/shop/| A["FastAPI app"]
    B["Brand's studio"] -->|"/api/ (login)"| A
    A --> Q["Try-on queue"] --> M["FASHN on Kaggle, or Gemini"]
    A --> C["Tailor chat"] <-->|tool calls| G["Gemini"]
    C --> S["Size advice<br>plain arithmetic, no AI"]
    A --> S
    A --> D[("SQLite + photos")]
```
- **Sizes don't come from AI.** Each fabric needs some room over the body: 0 inches for stretchy georgette, 2 for coarse khadi. The smallest size with enough room at the chest and waist wins. The same measurements always give the same answer, and the app can explain it.
- **The chat works from the shop's own data.** Gemini gets four tools: search products, show products, recommend a size and look up garment notes. Product cards and sizes come from those tools, not from the model's memory.
- **The chat always answers.** If the main Gemini model is overloaded or out of quota, a lighter one takes over. If both fail, simple rules answer from the same tools.
- **The widget lives in a shadow DOM**, so a shop's styles and Darzi's can't break each other.
- **The model can be swapped.** Each one is a class in `app/providers/`. The screens stay the same.

### Privacy and safety
- Shoppers can only use `/api/shop/`. Every other address is closed without the studio login, including new ones added later. A test checks each one.
- Shoppers' photos and pictures never appear in the studio. The staff only see numbers, like what gets tried on the most.
- A shopper can delete their photo at any time, and it's deleted by itself after 7 days (`KEEP_PHOTOS_DAYS`).
- Photo addresses are long and random. The studio password is stored as a salted scrypt hash. Wrong passwords, try-ons and chat messages are limited per visitor.
- The first password can only be chosen on the computer that runs the app.

| Folder | What's inside |
|---|---|
| `app/static/widget/` | The two buttons, their window and the chat |
| `app/static/shop/` | The demo shop |
| `app/sizing.py`, `app/knowledge/` | Size advice and garment data |
| `app/tailor.py`, `app/gemini.py`, `app/products.py` | The chat, the Gemini client and product search |
| `app/providers/` | Try-on models |
| `app/login.py`, `app/routes/shop.py` | The studio login and everything a shopper may use |
| `tests/` | `pip install -r requirements-dev.txt`, then `python -m pytest -q` |

## Put it online
### Free demo on Render
`render.yaml` holds all the settings.

1. On [Render](https://render.com), choose **New > Blueprint** and pick this repository.
2. Render asks for `STUDIO_PASSWORD` (at least 10 characters) and `GEMINI_API_KEY` (optional, for the chat).
3. The try-on starts with the test model. For real pictures, turn on billing at Google, set a monthly spend cap there, and change `PROVIDER` to `gemini` in Render's **Environment** page.

The free server sleeps after 15 minutes without visitors, so the first visit can take about a minute. It also forgets its files each time: the demo shop comes back by itself, but clothes added in the studio, history and the daily picture count don't.

### A real shop
Use a paid server with a permanent disk, and point `DATA_DIR` at it. The app is one process, so run a single copy. Then:

- Set `HOST=0.0.0.0`, `BEHIND_PROXY=on`, a strong `STUDIO_PASSWORD` and `GEMINI_API_KEY`. Use `BEHIND_PROXY` only if all traffic goes through your host's proxy.
- List the clothing websites in `ALLOWED_SITES`.
- Serve it over https. Phones only allow the camera on https pages.
- Set `DEMO_SHOP=off` to start with an empty catalogue.

## Not done yet
- Results haven't been compared on many Bangladeshi clothes yet. Sharees are the hardest, so test them before promising anything to a shop.
- The garment notes and room values haven't been checked by a tailor. Shops should enter their own size charts in the studio.
- One installation serves one shop.
- FASHN's human-parser part has its own licence. Check it before selling with FASHN.

## Credits
FASHN VTON v1.5 (Apache-2.0). Fonts: Bodoni Moda and Hanken Grotesk (SIL Open Font License). Demo photos are CC0 or CC BY-SA, listed in the shop under **Photo credits** and in `app/demo/products.json`. Backgrounds were removed and pictures cropped; the CC BY-SA ones stay under the same licence.

## Author and licence
Made by [Ilhan Hasan](https://github.com/its-ilhan). © 2026 Ilhan Hasan, all rights reserved: you're welcome to read the code, but ask before using it. The fonts, demo photos and models listed above keep their own licences.
