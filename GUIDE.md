# Setting up the UnSpoil knowledge folder on GitHub (about 10 minutes, nothing to install)

This folder is the "brain feed" of the app. Once it is on GitHub, a small job runs by itself every day, reads the open public sources
(Wikipedia, Wikidata, TVMaze, AniList, IMDb poster suggestions and the news feeds of Variety, Deadline, THR, Collider, Screen Rant, Polygon, IGN,
GameSpot and Anime News Network) and writes fresh files. The app downloads those files on Wi-Fi, twice a day, and uses them to know more about
the titles you protect (characters, names a title may reveal, release dates) and to show the lists of new and hyped titles with posters.

The app already works without this. Without it, the app still uses the starter files that are inside it, and it researches each title
by itself when you protect it. This folder only makes it smarter and fresher.

You never need a key, a card or a paid account. One optional extra (free Google AI key) is described at the end.

---

## Step 1: make the repository

1. Sign in at https://github.com with the account **unspoil-ayn-app**.
2. Click the **+** at the top right, then **New repository**.
3. Repository name: **unspoil-knowledge** (exactly this, lower case).
4. Choose **Public**. (It must be public so the app can download the files without logging in.)
5. Leave "Add a README" **unticked**. Click **Create repository**.

## Step 2: upload this folder

1. On the empty repository page click **uploading an existing file**.
2. Open the folder `github-knowledge` from the UnSpoil zip on your PC. **Select everything inside it** (the folders `.github`, `scripts`,
   `knowledge`, `discovery` and the files `README.md`, `GUIDE.md`, `.keepalive`) and drag it all into the browser page.
   - If the `.github` folder does not appear because it starts with a dot, show hidden files in Windows Explorer
     (View > Show > Hidden items) and drag again. The file `.github/workflows/daily.yml` is the one that matters.
3. Scroll down, click **Commit changes**.

## Step 3: allow the job to save its files

1. In the repository click **Settings** > **Actions** > **General**.
2. Under "Actions permissions" choose **Allow all actions and reusable workflows**.
3. Scroll to "Workflow permissions", choose **Read and write permissions**, click **Save**.

## Step 4: run it once by hand

1. Click the **Actions** tab. If GitHub asks "I understand my workflows, go ahead and enable them", click it.
2. On the left click **Daily knowledge update**, then the **Run workflow** button, then the green **Run workflow**.
3. After about 5 to 15 minutes the run shows a green tick. The folders `knowledge` and `discovery` now hold fresh files.
   (If a run shows a red cross, open it, and look at the step name that failed. A failed source never stops the others; the job just keeps yesterday's file.)

From now on it runs by itself every day at 03:17 UTC. Nothing else is needed.

## Step 5: check that the app can see it

Open this address in a browser on any device:

    https://raw.githubusercontent.com/unspoil-ayn-app/unspoil-knowledge/main/knowledge/avengers-doomsday.json

If you see text starting with `{` the folder is live and the app will find it. If the name of the repository or the account is ever different,
change the single line in the app code: `app/src/main/kotlin/com/unspoil/app/network/KnowledgeConfig.kt` (`RAW_BASE`). That is the only place.

## It keeps itself alive

GitHub switches scheduled jobs off after 60 days without activity. The job prevents that two ways every day: it saves a small heartbeat file
(`.keepalive`), and it calls the GitHub API to re-enable its own schedule, which restarts the 60 day timer. You do not have to do anything.
If you ever see the Actions tab say "scheduled workflows are disabled", open the workflow and click **Enable workflow** once.

## Optional: a free Google AI key (makes the "names a title may reveal" smarter)

1. Go to https://aistudio.google.com/app/apikey, sign in, click **Create API key**, copy it.
2. In the repository: **Settings** > **Secrets and variables** > **Actions** > **New repository secret**.
3. Name: `GEMINI_API_KEY`   Secret: paste the key. Click **Add secret**.

The job then asks Gemini to pick likely names out of the news snippets. A name is only accepted if the snippets really contain it, so it cannot
invent names. Without the key everything still works with the rule based reader.

## What is in the folder

| Path | What it is |
|---|---|
| `.github/workflows/daily.yml` | The daily schedule and the keep-alive step |
| `scripts/build_knowledge.py` | The research job (Python, standard library only) |
| `scripts/titles.json` | Extra titles to always track. Add a line to track another title |
| `knowledge/*.json` | One file per title: names, cast, characters, hidden names, release date |
| `discovery/*.json` | The lists of new and hyped titles (movie, series, game, anime) with poster links |
| `.keepalive` | A heartbeat, rewritten by the job |

Curated names in `knowledge/` are never removed by the job. It only adds.


## Round 4 note
The daily job now also writes a short, spoiler-free `premise` into each `knowledge/<title>.json` (taken only from the article's Premise, Synopsis or Setting section, never from the plot). An existing premise is never overwritten, so you can edit one by hand.


## Round 8 note: the premise bank
`scripts/build_premises.py` now writes `premises/<xx>.json` (short, spoiler-free premises, rewritten by a language model from the real source text and checked by hard rules; GitHub Models with the workflow token, no key, then optional `GEMINI_API_KEY`). The app reads them by title and year. The setup steps are the same as above, plus: in Step 3 nothing changes (the workflow asks for `models: read` itself). Step-by-step in plain words, in Banglish: `GUIDE_BN.md`. If the "Write premises" log says HTTP 401 or 403 for `github:`, add the Gemini secret (see the optional step) and run the workflow again.
