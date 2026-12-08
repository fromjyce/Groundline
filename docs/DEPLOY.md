# Deploy runbook: public Hugging Face Space

How to publish the Groundline app as a **public** Hugging Face Docker Space, check that it works, and roll it
back. Run it from a clone of the repository on macOS (arm64). It takes about 30 min, most of it the Space
build.

> **What "public" means here.** Anyone with the URL can use the app anonymously. It serves only synthetic
> diagrams and precomputed results, and it holds **no credentials**. The only outbound calls are the
> bring-your-own-key model tests, and those go only to an allowlist of provider endpoints with the visitor's
> own key. That key is never stored, logged or cached. If you want judges-only access instead, create the
> Space as **Private** in step 2 and invite them: everything else is identical.

## Option A: Streamlit Community Cloud (free, deploys from GitHub)

Use this if a Docker Space is not available on your plan. Nothing is built in the cloud except the Python
environment; the app reads the macOS-built `data/showcase` from the repository.

1. Commit what the app reads and push to `main`:
   ```bash
   git add app/requirements.txt app/streamlit_app.py pyproject.toml data/showcase data/cache docs
   git commit -m "deploy: Streamlit Community Cloud"
   git push
   ```
   `data/showcase` (~95 MB of JSON and PNG) must be in the repo: the cloud runs Linux, and rebuilding it
   there would change image bytes and orphan the cached model answers.
2. share.streamlit.io → sign in with GitHub → **Create app** → **Deploy a public app from GitHub**.
3. Repository `fromjyce/Groundline`, branch `main`, main file path `app/streamlit_app.py`.
4. **Advanced settings** → Python **3.11**. Leave **Secrets empty**: the app needs none.
5. Optional: set a custom subdomain (e.g. `groundline`). Click **Deploy** and wait for the first build
   (a few minutes; it installs `app/requirements.txt`, pinned from `uv.lock`).
6. Smoke test the public URL in a private browser window (step 5 below applies unchanged).

Updating: every push to `main` redeploys. Rolling back: revert the commit and push, or reboot the app from
its menu. The app is public; to restrict it, use the app's **Share** settings to make it private and invite
viewers by email.

## Option B: Hugging Face Docker Space

## 0. Prerequisites (once per machine)

| Need | Check | Install |
|---|---|---|
| Python 3.11 + uv | `uv --version` | `pip install uv` (or `brew install uv`) |
| Repo dependencies | `make check` passes | `make setup` |
| Hugging Face account | can log in at huggingface.co | sign up |
| HF **write** token | huggingface.co → Settings → Access Tokens → *New token*, role **Write** | — |
| Docker (optional, local test only) | `docker version` | Docker Desktop / colima |

Log the CLI in. The token is stored by `hf` in your user config, not in this repository:

```bash
uv run hf auth login          # paste the write token; answer "n" to "add as git credential"
uv run hf auth whoami         # prints your HF username
```

## 1. Build and verify the release locally

```bash
git status                    # know exactly what you are about to ship
make check                    # must pass: ruff, mypy --strict, full test suite
make showcase                 # ~15 min, offline: rebuilds runs/showcase and the shipped data/showcase
uv run python scripts/make_report.py   # regenerates docs/RESULTS.md from that showcase
make app                      # http://127.0.0.1:8501 — click through every tab (checklist in step 5)
```

`make showcase` replays model answers from `data/cache/` only, so it needs no key and spends no budget. If you
collected more responses since the last build (`make collect`), rebuild so the app shows them.

**Why the showcase is built here and not in the container:** cached model responses are keyed by the exact
image bytes. Renderer byte-identity is verified on macOS arm64, not on Linux, so the image ships the
macOS-built `data/showcase` instead of re-rendering it (docs/DECISIONS.md, 2026-12-08).

### Optional: test the container locally

```bash
docker build -t groundline .
docker run --rm -p 127.0.0.1:7860:7860 groundline     # loopback only; do not publish on 0.0.0.0
open http://127.0.0.1:7860
```

Inside the container Streamlit binds `0.0.0.0:7860` so the Spaces proxy can reach it. The `-p 127.0.0.1:…`
mapping keeps your local test private to your machine.

## 2. Create the Space (once)

1. huggingface.co → **New** → **Space**.
2. Owner: your user or org. Name: `groundline`.
3. SDK: **Docker** → template **Blank**.
4. Hardware: **CPU basic** (free) is enough. Live certification takes about 1–3 s per item.
5. Visibility: **Public**, or **Private** for judges-only (see the note at the top).
6. Create. Leave the Space empty; the deploy script uploads everything.

Do **not** add any secrets or variables to the Space. The app needs none.

## 3. Deploy

```bash
scripts/deploy_hf.sh <hf-username>/groundline
```

The script:

- refuses to run if `data/showcase` is missing, or if `.env` is not excluded by `.dockerignore`;
- copies only what the image needs (`Dockerfile`, `pyproject.toml`, `uv.lock`, `src`, `configs`, `scripts`,
  `app`, `data`, `.streamlit`, plus the Space card from `deploy/hf/README.md`) into a temporary folder;
- deletes any `.env*`, `*.pem` and `.DS_Store` from that folder;
- scans it for credential-shaped strings (Groq, OpenAI-style, Google, HF tokens) and **aborts** if it finds one;
- uploads the folder with `hf upload` as one Space commit tagged with the current git short hash.

It never uploads `.env`, `runs/`, `docs/`, tests or git history.

## 4. Watch the build

Open `https://huggingface.co/spaces/<hf-username>/groundline` → **Logs** → **Build**. Expect:

- `uv sync --frozen` installs the locked dependencies;
- `RUN test -f data/showcase/summary.json` passes (if it fails, the showcase was not uploaded: rerun step 1);
- status changes **Building → Running**. A first build takes about 5–10 min.

If the build fails, the **Build** log shows the failing Dockerfile step. Fix it locally, `make check`, and
rerun step 3.

## 5. Smoke test the public URL

Use a private/incognito window, i.e. a visitor with no HF login.

| Tab | Do | Expect |
|---|---|---|
| Overview | load the page | 4 headline numbers, pipeline strip, a certified base/twin pair with green ✓ checks |
| Live factory | Q1, bin 1, seed 7 → *Generate & certify* | "Certified pair" in about 1–3 s, plus the base/twin/diff/ID-buffer tabs |
| Live factory | Q5 (any seed) | either certified, or a clear `NECESSITY_UNTESTED` explanation |
| Live factory | *Load benchmark example* for Q2 | certifies live (blind answers replayed from cache) |
| Live factory | toggle *Randomise drawing style* | styled sheet; certified or a `LOW_CONTRAST`/other reason code |
| Try it yourself | answer 2–3 tasks | score updates; *Download my answers* gives a CSV |
| Test a model | leave the key empty | button disabled; nothing is sent |
| Results | scroll | heatmap, reject reasons, defect table incl. controls, model table (or NOT MEASURED) |
| Dataset | *Prepare dataset* → *Download* | a zip with `data.jsonl`, `images/`, `README.md`, `SHA256SUMS` |

Health check from a terminal: `curl -fsS https://<hf-username>-groundline.hf.space/_stcore/health` prints `ok`.

Optional end-to-end check of bring-your-own-key: paste a **throwaway** key in *Test a model* and run one pair.
Then revoke the key. The Space logs show no key, prompt or response.

## 6. Publish

- Put the Space URL in `README.md` (top section) and in the submission form.
- Commit and push the repository (`git push origin main`). The Space and the repo are separate; the Space
  commit message carries the git hash it was built from.

## Update an existing deployment

Repeat steps 1, 3, 4 and 5. Each deploy is a new Space commit; the Space rebuilds automatically.

## Roll back

Space page → **Files** → **History** → pick the last good commit → *Revert*. Or redeploy from a known-good
git checkout:

```bash
git checkout <good-hash> && make showcase && scripts/deploy_hf.sh <hf-username>/groundline && git checkout main
```

To take the app offline immediately: Space → **Settings** → **Pause** (or change visibility to Private).

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `data/showcase missing` | showcase not built on this machine | `make showcase` |
| `refusing to deploy: … credential` | a key-shaped string in a shipped file | find it with the printed path, remove it, rotate the key |
| `401` from `hf upload` | read-only or expired token | new **Write** token, `uv run hf auth login` |
| Build fails at `uv sync --frozen` | `uv.lock` out of date | `uv lock`, commit, redeploy |
| App shows "Showcase not built" | `data/showcase` not uploaded | rerun step 1 then step 3 |
| Benchmark shows NOT MEASURED | responses not yet collected for these images | `make collect`, then steps 1 and 3 |
| Slow first load | cold start after the Space slept | free Spaces sleep when idle; the first visit wakes them |

## Security checklist (tick before every public deploy)

- [ ] `git ls-files | grep -E '(^|/)\.env'` prints only `.env.example`.
- [ ] `git log -p | grep -E 'gsk_|sk-[A-Za-z0-9]{20}|AIza|hf_[A-Za-z0-9]{30}'` prints nothing (history too).
- [ ] No secrets or variables are set on the Space.
- [ ] The Space visibility (Public/Private) is the one you intend.
- [ ] Local runs bind `127.0.0.1` (`.streamlit/config.toml`). Only the container binds `0.0.0.0`, behind the
      Spaces HTTPS proxy.
