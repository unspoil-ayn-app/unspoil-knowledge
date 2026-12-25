# GitHub setup — step by step (Banglish, ~15 minute)

Ei setup korle app-er summary (premise) gulo real, short, spoiler-free hobe: cast, production, direction, "The film follows" kichu thakbe na. Tumi ekta kaj korbe: GitHub-e folder upload kora. Baki shob GitHub nijei kore.

Ami (Claude) tomar GitHub account-e login korte pari na, tai repository banano ar upload korar kaj tomake korte hobe. Kintu shob ready kora ache, sudhu click ar drag-drop.

## Ki hocche (short)
- Proti din GitHub ekta job chalay. Job notun/hyped film, series, game, anime-r real source text (Wikipedia intro + story-r shuru, TVMaze/AniList/Steam-er official synopsis) niye ekta language model-ke diye 1-2 line-er premise lekhay.
- Hard rule diye check kore: cast, director, production, release, sequel/saga, "The film follows", spoiler (die, twist, ending) thakle reject. Source-e story-r kotha na thakle premise-i lekha hoy na (guess kore na).
- App oi premise gulo download kore title page-e dekhay. App kichu pathay na.
- App-er bhitorei 66-ta big title-er premise already ache (seed), tai GitHub setup-er age-i oi gulo bhalo dekhabe.

## Step 1 — repository banao
1. https://github.com e **unspoil-ayn-app** account-e login koro.
2. Upore dane **+** > **New repository**.
3. Repository name: **unspoil-knowledge** (ekdom eibhabe, small letter).
4. **Public** select koro (app login chhara download korbe, tai public must).
5. "Add a README" **tick dio na**. **Create repository** click koro.

## Step 2 — folder upload koro
1. PC-te UnSpoil.zip unzip koro. Bhitore **github-knowledge** folder ache.
2. GitHub-e notun repository page-e **uploading an existing file** link-e click koro.
3. github-knowledge folder-er **bhitorer shob kichu** select koro (folder `.github`, `scripts`, `knowledge`, `discovery`, `premises` ar file `README.md`, `GUIDE.md`, `GUIDE_BN.md`, `premises-tried.json` jodi thake, `.keepalive`) ar browser-e drag-drop koro.
   - `.github` folder na dekhale Windows Explorer-e **View > Show > Hidden items** on koro, abar drag koro. `.github/workflows/daily.yml` file-ta shobcheye important.
   - Onek file (premises-e 100+ ta), upload hote ektu shomoy lagbe. Shesh hole niche **Commit changes** click koro.
   - Jodi browser "too many files" bole: ager 3-ta folder (`.github`, `scripts`, `knowledge`) age upload koro, commit koro, tarpor `premises` ar `discovery` folder alada kore upload koro.

## Step 3 — job-ke save korar permission dao
1. Repository-te **Settings** > **Actions** > **General**.
2. "Actions permissions": **Allow all actions and reusable workflows**.
3. Niche "Workflow permissions": **Read and write permissions** select koro, **Save**.

## Step 4 — (khub bhalo, optional) Google AI key, backup hishebe
GitHub-er free model (GitHub Models) kono key chhara kaj kore. Kintu rate limit ache. Backup hishebe free Google key dile ekta kaj bondho hole onnota chalay.
1. https://aistudio.google.com/app/apikey e jao, **Create API key**, copy koro.
2. Repository: **Settings** > **Secrets and variables** > **Actions** > **New repository secret**.
3. Name: `GEMINI_API_KEY`  Secret: key paste koro. **Add secret**.

## Step 5 — ekbar hate chalao
1. **Actions** tab. "I understand my workflows, go ahead and enable them" ashle click koro.
2. Baam-e **Daily knowledge update** > **Run workflow** > sobuj **Run workflow**.
3. 15–40 minute por sobuj tick ashbe. Red cross hole run-e dhuke je step fail hoyeche tar naam dekho. **Write premises** step fail holeo baki kaj save hoy (continue-on-error).
4. Oi run-er **Write premises** step khule log-e shesh line dekho: `added N premises in M calls`. N > 0 mane bank bhorche.
   - Log-e `HTTP 401`/`403` for `github:` dekhle: GitHub Models ei account-e off. Step 4-er Gemini key dao, abar Run workflow.
   - `No model available` dekhle: Step 3-er permission thik na, ba key nei. Step 3 ar 4 dekho.

Er por din-e ekbar nijei chole (03:17 UTC). Protidin proy 600-ta notun title-er premise jog hoy. Ekta title-er source-e story-r kotha na thakle oi title kichu pay na ar 2 shoptah por abar try hoy.

## Step 6 — thik hoyeche kina dekho
Browser-e ei address-gulo kholo:
- `https://raw.githubusercontent.com/unspoil-ayn-app/unspoil-knowledge/main/knowledge/avengers-doomsday.json`  — `{` diye shuru hole repository live.
- `https://raw.githubusercontent.com/unspoil-ayn-app/unspoil-knowledge/main/premises/82.json`  — `{` diye shuru hole premise bank live.

## Step 7 — app-e
1. Settings-e knowledge sync **on** (Wi-Fi te) thakuk.
2. App open kore 2-3 minute Wi-Fi-te rakho. Title page kholo: summary notun premise hoye jabe. (Proti 6 ghonta-y app bank dekhe purono summary badle dey.)

## Kichu bhul hole
- Repository-r naam ba account alada hole: `app/src/main/kotlin/com/unspoil/app/network/KnowledgeConfig.kt`-er `RAW_BASE` line-ta ekmatro jaygay badlate hobe.
- Kono title-er summary ekhono kharap dekhale oi title-er naam amake pathao; seta bank-e hand-written dile shathe shathe thik hoy (`scripts/seed_premises.py`-e ekta line).

## Notun: app nijei shikhe (machine learning)
- App-er bhitore ekta chhoto learner ache (logistic regression). Tumi "Not a spoiler" chaple ba "I missed one" dile se shikhe. Ar nijer upor nirbhor kore shikhe: strong spoiler jeta cover-e theke gelo, ar weak evidence-er je item keu report korlo na.
- Proti din GitHub job news theke shikhe ei shoptahe spoiler-er mto kotha ki (`scripts/train_prior.py`, output `models/prior.json`) ar app seta nijer shikhar shathe jog kore. Alada kono setup lage na: Step 5-er "Run workflow" ei kaj-o kore. Log-e "Learn the weekly prior" step-e `held-out accuracy` ar `wrote ... models/prior.json` dekhle thik.
- Je kono somoy Settings theke learning reset korle learner-o reset hoy.

## Folder-e ki ache
| Path | Ki |
|---|---|
| `.github/workflows/daily.yml` | Dainik schedule: knowledge, premise, save, keep-alive |
| `scripts/build_knowledge.py` | Names, cast, characters, release date, discovery, leak phrases |
| `scripts/build_premises.py` | Premise bank job (model + hard rules) |
| `scripts/seed_premises.py` | Hand-written starter premises (66-ta) |
| `premises/xx.json` | Premise bank (sha1-er prothom 2 hex diye bhag kora) |
| `premises-tried.json` | Kon title kobe try kora hoyeche |
| `scripts/train_prior.py`, `scripts/spoiler_model.py` | Cloud learner: news theke weekly prior |
| `models/prior.json` | App-er learner-er prior |
| `knowledge/*.json`, `discovery/*.json` | Ager moto |
