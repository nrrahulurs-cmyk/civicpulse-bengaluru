# Telegram setup

Telegram bots are free and need no business verification.

1. In Telegram, open [@BotFather](https://t.me/BotFather) (blue tick) and send `/newbot`.
2. Enter the name `CivicHelp`, then a username ending in `bot`. The username cannot be changed later.
3. Copy the token from @BotFather. Run this from the project folder and press Return when asked. It reads the copied token (on a Mac) and saves it only in the git-ignored `.env`.

   ```bash
   python3 backend/scripts/telegram_setup.py
   ```

4. Give the bot its CivicHelp name, descriptions, commands and picture. It changes only what differs.

   ```bash
   python3 backend/scripts/telegram_ops.py branding
   ```

5. Start the app.

   ```bash
   python3 run.py
   ```

6. Open the bot link printed in step 3, tap **Start**, and report a problem. It appears on the officer dashboard with a Telegram badge.

## Talking to the bot

Citizens can write in Kannada or English, in their own words, without commands. The keyboard under the text box has Report, My complaints, Services and Help. The commands are:

| Command | What it does |
| :--- | :--- |
| `/start` | Start CivicHelp, or offer to continue an unfinished report |
| `/report` | Report a civic issue |
| `/status` | Track a complaint. `/status CP-BLR-2026-00196` opens that one |
| `/myreports` | View personal complaints, open ones first |
| `/services` | Civic and emergency helplines, with their sources |
| `/language` | Change language |
| `/help` | Get assistance, including a message to the staff |
| `/cancel` | Cancel current operation |
| `/privacy` | Privacy information |

`/track` and `/menu` from older versions still work. The design is in [ADR-016](adr/ADR-016-telegram-conversation.md).

On a phone, share a **Location** or type the locality or landmark. On a computer, you can also paste coordinates such as `12.9716, 77.5946`. Reports with uncertain locations can be confirmed for [manual routing review](BENGALURU_ROUTING.md).

The bot answers only while the app is running on this computer. If the token is ever exposed, send `/revoke` to @BotFather and repeat step 3.

## Multimodal evidence and local AI

Citizens can send Kannada, English or mixed-language text, a photo album, a voice note, a video, a PDF or UTF-8 TXT document, and a Bengaluru location pin in any order. The bot asks for missing details and shows the current summary. Only the latest **Submit** button registers a new complaint. An additional item updates the summary and invalidates the earlier button. An unreadable recording can still accompany a written complaint.

- On the 16 GB Apple M4 development Mac, the existing **Gemma 3 4B** Ollama model handles structured text and photo recommendations. For video, it sees one redacted frame. **Whisper large-v3-turbo**, using the existing quantized whisper.cpp checkpoint, transcribes audio locally. **Qwen3-Embedding 0.6B** supplies semantic similarity. All three are optional for registration. The built-in bilingual rules, scikit-learn classifier, priority engine, citizen edits, and pin validation continue offline.
- For local inference, run Ollama on the same computer and preload `gemma3:4b` and `qwen3-embedding:0.6b`. The latter is about 639 MB in Ollama. `LOCAL_LLM_ENABLED=false` disables both Ollama readers and embeddings. `WHISPER_ENABLED=false` disables Whisper. Retain the cached checkpoint, or point `WHISPER_CPP_MODEL_PATH` at it. The app never pulls a model during a complaint.
- The hosted Bot API download ceiling is 20 MB. CivicHelp's defaults are 10 MiB for photographs and documents, and 16 MiB for audio and video. The lower limit applies. Reduce the file size if Telegram or CivicHelp declines it. PDF and TXT are retained as supporting documents. The bot reads the citizen's description or caption to extract complaint details.
- Host scanning checks signatures, file types and active PDF content. In staging and production, configure ClamAV with current signatures. The Docker backend includes ClamAV and mounts `CLAMAV_DATABASE_PATH` at `/var/lib/clamav` read-only. Set that variable to an absolute directory of current ClamAV signatures from a trusted `freshclam` job. When antivirus is unavailable or errors, the bot declines the upload and can continue with text and a pin.
- Image processing strips metadata, limits image size and attempts to blur detected faces and number plates. The authenticated portal requests a 320 px thumbnail and can still open the full sanitized photo. Photos, audio, video and documents are accessible only after a grievance attachment is saved and the requester passes the existing scope check.
- Known contact and identifier patterns are removed from intake text, captions, transcripts and TXT documents. Photo blur can miss people and plates. Audio can still contain spoken personal details, and video and PDF files can contain visible identifiers. Only send evidence relevant to the issue.

Use of Gemma is subject to Google's [Gemma Terms and prohibited-use policy](https://gemma.ai/resources/terms/). Whisper code and model weights use the [MIT license](https://github.com/openai/whisper#license). Qwen3-Embedding 0.6B uses [Apache 2.0](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B). Telegram documents the cloud download limit and authenticated bot file retrieval in [getFile](https://core.telegram.org/bots/api#getfile).

### Optional hosted AI on Workers Free

CivicHelp can use OpenAI GPT-OSS 120B for written complaint text and Google Gemma 4 26B for photos. Both are hosted by Cloudflare Workers AI and listed with zero data retention. Workers Free provides 10,000 neurons a day and rejects excess usage. [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/) · [GPT-OSS 120B](https://developers.cloudflare.com/workers-ai/models/gpt-oss-120b/) · [Gemma 4](https://developers.cloudflare.com/workers-ai/models/gemma-4-26b-a4b-it/)

1. Use a dedicated Cloudflare account on Workers Free without subscriptions or a payment method. Review the model terms linked from their catalog pages.
2. Create a scoped token for that account with Workers AI Read, Workers AI Edit, and Billing Read. Set `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_AI_ENABLED=true` in the backend environment and restart it. Keep the token out of chat, source control and screenshots. [Workers AI API setup](https://developers.cloudflare.com/workers-ai/get-started/rest-api/) · [Subscription verification API](https://developers.cloudflare.com/api/accounts/subscriptions/methods/get/)
3. In an open Telegram report, use `/ai` or choose **AI options** under Help. Each report starts on local processing. The citizen must opt in before the app can send complaint text or new sanitized photos to Cloudflare. Voice notes, voice transcripts, videos, documents and GPS pins stay on CivicHelp for processing. A new report starts with a new choice.
4. Verify the setup with a fabricated complaint and a non-identifying test photo. Submit the draft and check the grievance reference and evidence in the portal. A failed account check, quota error or unusable model answer falls back to local inference and the existing rules. Keep the account on Workers Free to preserve the hard quota.

For local duplicate suggestions, `ollama pull embeddinggemma:300m` and `LOCAL_EMBED_MODEL=embeddinggemma:300m` enable EmbeddingGemma. Older vectors from another model are excluded from semantic comparisons. Existing exact-match and distance safeguards still apply. In a 10-case bilingual smoke test, EmbeddingGemma ranked the correct candidate first in 6 cases and the earlier model in 2. At the existing 0.86 threshold, EmbeddingGemma accepted 2 correct matches and 1 unrelated candidate. This sample is too small to establish a production accuracy rate. [EmbeddingGemma model card](https://huggingface.co/google/embeddinggemma-300m)

### Kannada voice pilot on the native backend

The current CivicHelp setup uses local OpenAI Whisper through whisper.cpp. Keep `WHISPER_ENABLED=true` and `WHISPER_ALLOW_DOWNLOAD=false`, with the selected local checkpoint available to the backend. Leave `KANNADA_ASR_MODEL_DIR` unset for Whisper-only transcription. Citizen recordings stay on the backend host for inference. [OpenAI Whisper code and weights](https://github.com/openai/whisper#license)

1. Install `sherpa-onnx==2.0.4` in the Python environment that runs the backend.
2. Place the vetted `kn/model.int8.onnx` and the matching root `tokens.txt` together in a local directory. The tested ONNX export is revision `9721eb71eea141fae0982cfcdb9dd2e3d4953c4a`. Its model SHA-256 is `b226ce7e4ea35b0dd66991964bd00e011b6b14b0fcdf4f7d1cccd777781c94dc`. [Tested export](https://huggingface.co/parismitaglobalsolutions/indicconformer-sherpa-onnx/tree/9721eb71eea141fae0982cfcdb9dd2e3d4953c4a) · [AI4Bharat source model](https://huggingface.co/ai4bharat/indicconformer_stt_kn_hybrid_ctc_rnnt_large)
3. Set `KANNADA_ASR_MODEL_DIR` to that directory and restart the native backend. The option applies to conversations using Kannada. Keep Whisper enabled to cover English and to handle missing or unusable Kannada model output. The Kannada model still needs validation for place names and code-switched speech before public rollout. To use Whisper exclusively, remove `KANNADA_ASR_MODEL_DIR`.

For a mixed-language pilot, set `KANNADA_ASR_ENGINE=shruti` and point `KANNADA_ASR_MODEL_DIR` at the five files under `kn/sherpa-onnx` from the pinned Apache 2.0 export. Shruti can preserve English words in Latin script. It made more word errors on the read-Kannada holdout, so the default remains IndicConformer. Neither model supplies the filing location. The citizen provides the location by map pin, coordinates, or written locality. [Pinned Shruti Kannada export](https://huggingface.co/udgamlabs/Shruti-ONNX/tree/a15d53d46583a36213432797e4f5318d9f552437/kn/sherpa-onnx)


## Check and recover

This shows the bot, the receiving mode and the queues:

```bash
python3 backend/scripts/telegram_ops.py status
```

Messages and replies are retried automatically. After fixing a longer fault, this queues the failed ones again. It leaves out replies that may already have arrived:

```bash
python3 backend/scripts/telegram_ops.py retry-failed
```

| Dashboard says | Meaning |
| :--- | :--- |
| connected | Working |
| temporarily unavailable | Telegram or the database cannot be reached. The app keeps trying |
| rejected the bot token | Repeat step 3, then restart the app |
| is being used by another program | Another copy receives for this bot. Stop it |
| is run by another server | Normal for a second server. It takes over if the first one stops |

## Production

**Polling** (the default) needs no public address. **Webhook** mode needs a server with HTTPS on port 443, 80, 88 or 8443. Set these in the server's environment and restart. To go back, set `TELEGRAM_MODE=polling`.

| Setting | Value |
| :--- | :--- |
| `TELEGRAM_MODE` | `webhook` |
| `TELEGRAM_WEBHOOK_URL` | `https://<your host>/api/v1/webhooks/telegram` |
| `TELEGRAM_WEBHOOK_SECRET` | At least 32 random letters and digits |

Set `MESSAGING_IDENTITY_KEY` to at least 32 random characters. The app refuses to start without it. Back it up apart from the database and never change it, because it links citizens to their conversations. An existing `WHATSAPP_PHONE_HMAC_SALT` still works under its old name.

Do not set this key on the current development computer. Its conversations use the built-in development key.

## Demo officer login

The local demo officer's email and password are the `DEV_BOOTSTRAP_ADMIN` lines in `.env`. This prints its current two-factor code:

```bash
python3 backend/scripts/demo_login_code.py
```
