# LinkedIn Agent

Local achievement-management and writing workspace for preparing reviewable English LinkedIn post drafts.

## Features

- Import and categorize certificates, documents, projects and competition evidence.
- Extract text locally, flag sensitive information and review relevant excerpts.
- Draft and revise posts with a local Ollama model and editable writing guides.
- Preview captions and media, retain version history, approve drafts and record publication.
- Prepare profile text and reminders; the connected local application supports optional user-authorized LinkedIn integration.

## Branches

| Branch | Contents |
| --- | --- |
| [main](https://github.com/zeadhelal579-ux/linkedin-agent/tree/main) | Project overview |
| [frontend](https://github.com/zeadhelal579-ux/linkedin-agent/tree/frontend) | Original Arabic dashboard |
| [backend](https://github.com/zeadhelal579-ux/linkedin-agent/tree/backend) | Local Python server, archive, integration and runtime scripts |
| [ai](https://github.com/zeadhelal579-ux/linkedin-agent/tree/ai) | Model orchestration and editorial/evidence guides |
| [frontend-deploy](https://github.com/zeadhelal579-ux/linkedin-agent/tree/frontend-deploy) | Full interactive showcase with fictional sample records |

## Local operation

From the original prepared project folder, run:

```bash
bash run-local.sh
```

Open http://127.0.0.1:8765/. The local application uses Python and Ollama. Its private archive, account configuration and model weights are kept on the local machine.

The Vercel showcase uses browser-local sample data to demonstrate all six dashboard sections, with no real LinkedIn account or live publication.

## Stack

HTML, CSS, JavaScript, Python, Ollama, local OCR and the optional LinkedIn API.
