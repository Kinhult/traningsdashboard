# 🔥 Tränings- & Hälsodashboard (Strava + Apple Hälsa + Groq AI)

En helt kostnadsfri, privat tränings- och hälsodashboard byggd med **Streamlit**, **Supabase (PostgreSQL)**, **Strava API**, **GitHub Actions** och **Groq AI (`llama-3.3-70b-versatile`)**.

---

## 📁 Projektstruktur

- `app.py` – Streamlit-applikation med 6 flikar (Översikt, Löpning & Strava, Styrketräning, Sömnanalys, Du/Mål/AI-Coach, Statistik)
- `supabase_schema.sql` – SQL för tabellerna `workouts`, `strength_logs`, `sleep`, `recovery`, `body` och `goals`
- `sync_strava.py` – Hämtar löppass, GPS-polylines, deltider, puls, höjdmeter, watt och PR från Strava API till Supabase utan dubbletter
- `.github/workflows/strava_sync.yml` – Kör `sync_strava.py` automatiskt varje timme via GitHub Actions
- `requirements.txt` – Python-beroenden för Streamlit Community Cloud
- `.streamlit/config.toml` – Mörkt Strava/Apple Hälsa-tema

---

## 🚀 Snabbstart: Molntjänster (100 % gratis)

### 1. Supabase (Databas & REST API)
1. Skapa ett gratisprojekt på [supabase.com/dashboard](https://supabase.com/dashboard).
2. Öppna **SQL Editor**, klistra in hela innehållet från `supabase_schema.sql` och klicka **Run**.
3. Gå till **Project Settings → API** och kopiera:
   - **Project URL** (`SUPABASE_URL`)
   - **service_role** (eller `anon` om RLS är avstängt) nyckeln (`SUPABASE_KEY`)

### 2. Strava API (Löppass & GPS)
1. Gå till [strava.com/settings/api](https://www.strava.com/settings/api) och skapa en app (sätt *Authorization Callback Domain* till `localhost`).
2. Notera **Client ID** och **Client Secret**.
3. För att få en `STRAVA_REFRESH_TOKEN` med rätt läsbehörighet (`activity:read_all`), öppna denna URL i webbläsaren (byt ut `DIN_CLIENT_ID`):
   ```text
   https://www.strava.com/oauth/authorize?client_id=DIN_CLIENT_ID&response_type=code&redirect_uri=http://localhost/exchange_token&approval_prompt=force&scope=activity:read_all
   ```
4. Godkänn och kopiera `code=...` från adressfältet efter omdirigeringen.
5. Byt `code` mot din `refresh_token` med `curl` eller PowerShell:
   ```powershell
   Invoke-RestMethod -Method Post -Uri "https://www.strava.com/oauth/token" -Body @{
       client_id     = "DIN_CLIENT_ID"
       client_secret = "DIN_CLIENT_SECRET"
       code          = "DIN_CODE"
       grant_type    = "authorization_code"
   }
   ```
   Spara värdet från `refresh_token`.

### 3. GitHub Secrets (Automatisk synk varje timme)
Under ditt GitHub-repository: **Settings → Secrets and variables → Actions → New repository secret**:
- `STRAVA_CLIENT_ID`
- `STRAVA_CLIENT_SECRET`
- `STRAVA_REFRESH_TOKEN`
- `SUPABASE_URL`
- `SUPABASE_KEY`

Gå därefter till fliken **Actions → Sync Strava to Supabase → Run workflow** (kryssa gärna i *Hämta all historisk löpdata* första gången).

### 4. Groq API-nyckel (AI-Coach)
1. Skapa en gratis API-nyckel på [console.groq.com/keys](https://console.groq.com/keys).

### 5. Streamlit Community Cloud (Hosting)
1. Gå till [share.streamlit.io](https://share.streamlit.io) och klicka **New app**.
2. Välj ditt GitHub-repo, branch `main`, och huvudfil `app.py`.
3. Klicka **Advanced settings…** (eller efter deploy: **Settings → Secrets**) och klistra in:
   ```toml
   APP_PASSWORD = "ditt-valda-losenord"
   SUPABASE_URL = "https://ditt-projekt.supabase.co"
   SUPABASE_KEY = "din-supabase-nyckel"
   GROQ_API_KEY = "gsk_din_groq_nyckel"
   ```

---

## 📱 iOS Genväg: Synka sömn & steg från Apple Hälsa varje morgon (Gratis)

Med appen **Genvägar (Shortcuts)** på iPhone kan du skicka gårdagens steg och nattens sömn direkt till Supabase REST API utan tredjepartsappar.

### Steg 1: Skapa genvägen "Synka Hälsa till Dashboard"
Öppna **Genvägar → `+` (Ny genväg)** och lägg till följande block i ordning:

1. **Datum** → *Aktuellt datum*.
2. **Justera datum** → *Subtrahera 1 dagar* från *Aktuellt datum* (vi kallar detta `Igår`).
3. **Formatera datum** → Formatera `Igår` med eget format `yyyy-MM-dd` (spara i variabel eller använd direkt som `log_date` och `sleep_date`).

#### Del A: Hämta och skicka Steg (till tabellen `recovery`)
4. **Sök efter hälsoprov** *(Find Health Samples)*:
   - **Typ:** `Steg` *(Steps)*
   - **Startdatum:** `är på` → `Igår`
   - **Gruppera efter:** `Dag` *(valfritt, eller summera nedan)*
5. **Beräkna statistik** *(Calculate Statistics)* på hälsoproven:
   - **Åtgärd:** `Summa` *(Sum)* → sparar totala antalet steg.
6. *(Valfritt)* Lägg till ett **Sök efter hälsoprov** för `Hjärtfrekvensvariation` *(HRV)* och `Vilopuls` (välj *Senaste* / *Medel*).
7. **Hämta innehåll i URL** *(Get Contents of URL)*:
   - **URL:** `https://DITT-PROJEKT.supabase.co/rest/v1/recovery?on_conflict=log_date`
   - **Metod:** `POST`
   - **Rubriker (Headers):**
     - `apikey`: `DIN_SUPABASE_KEY`
     - `Authorization`: `Bearer DIN_SUPABASE_KEY`
     - `Content-Type`: `application/json`
     - `Prefer`: `resolution=merge-duplicates`
   - **Begärandetext (JSON):**
     ```json
     {
       "log_date": "[Formaterat datum yyyy-MM-dd]",
       "steps": [Summa steg],
       "hrv_ms": [HRV eller 0],
       "resting_hr": [Vilopuls eller 0],
       "recovery_index": 80,
       "source": "apple_health"
     }
     ```

#### Del B: Hämta och skicka Sömn (till tabellen `sleep`)
8. **Sök efter hälsoprov** *(Find Health Samples)*:
   - **Typ:** `Sömn` *(Sleep)*
   - **Startdatum:** `är under de senaste` → `1 dagar`
9. Använd **Sök efter hälsoprov** eller **Beräkna statistik / Upprepa för varje objekt** för att räkna ut sömntimmar (i Apple Hälsa mäts varaktighet i minuter eller sekunder beroende på filter — dela minuter med `60` med blocket **Beräkna** för att få timmar som t.ex. `7.5`).
   - Filtrera gärna separat på sömnvärde: `Djupsömn` (`deep_hours`), `REM` (`rem_hours`) och `Bassömn` (`core_hours`), och summera till `total_hours`.
10. *(Valfritt)* **Sök efter hälsoprov** för `Andningsfrekvens` *(Respiratory Rate)* och `Vilopuls` *(Resting Heart Rate)* → välj *Medel* / *Senaste*.
11. **Hämta innehåll i URL**:
    - **URL:** `https://DITT-PROJEKT.supabase.co/rest/v1/sleep?on_conflict=sleep_date`
    - **Metod:** `POST`
    - **Rubriker (Headers):**
      - `apikey`: `DIN_SUPABASE_KEY`
      - `Authorization`: `Bearer DIN_SUPABASE_KEY`
      - `Content-Type`: `application/json`
      - `Prefer`: `resolution=merge-duplicates`
    - **Begärandetext (JSON):**
      ```json
      {
        "sleep_date": "[Dagens datum yyyy-MM-dd]",
        "total_hours": [Total sömn i timmar],
        "deep_hours": [Djupsömn i timmar],
        "rem_hours": [REM i timmar],
        "core_hours": [Bassömn i timmar],
        "sleep_score": 85,
        "resting_hr": [Vilopuls],
        "respiratory_rate": [Andningsfrekvens],
        "source": "apple_health"
      }
      ```

### Steg 2: Automatisera varje morgon kl. 08:00
1. Öppna fliken **Automatisering** längst ned i iOS-appen **Genvägar**.
2. Tryck på `+` → **Tid på dygnet** → välj **08:00** och **Dagligen**.
3. Välj **Kör omedelbart** *(Run Immediately)* och stäng av *Meddela vid körning*.
4. Välj din genväg **Synka Hälsa till Dashboard**.

> 💡 **Tips:** Headern `Prefer: resolution=merge-duplicates` tillsammans med `?on_conflict=...` gör att du kan köra genvägen hur många gånger som helst samma dag utan att skapa dubbletter i Supabase!
