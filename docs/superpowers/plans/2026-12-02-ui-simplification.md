# ReelMatch UI Simplification Plan

> For agentic workers: implement task by task, verify after each one.

**Goal:** Tighten the editorial interface without changing Flask routes, SQLite FTS5 search, or the TF-IDF recommender.

**Architecture:** Keep the paper, ink, and brick identity. Reduce duplicated CSS, cut the long technical block on the home page, rewrite interface copy in plain Indonesian, and enhance the score-composition panel with progressive JavaScript.

**Tech stack:** Flask 3.1, Jinja, handwritten CSS/JS, pytest.

**Spec:** User brief in this session (Tahap 1-4).

## Global constraints

- Keep the palette `#F2EBDD`, `#191713`, `#A33B26`, sharp corners, no heavy shadows.
- Keep these tested strings: "Satu judul", "Lihat film dan rekomendasinya", "Teratas di tiap genre", "Masukkan satu judul.", "Film dengan nilai tertinggi", "Ada 2 film dengan judul yang sama.", "Pilih lewat tahun rilis atau sutradara", "Satu film cocok persis", "cocok sebagian", "Tidak ada film yang cocok", "Telusuri katalog tanpa kata kunci", "Film yang mirip", "Komposisi skor", "kemiripan", "Halaman TMDb", "Semua film di katalog", "Hapus filter", "Tidak ada film dengan filter ini", "Hapus semua filter", "Halaman ini tidak ada.", "content-based filtering", "Presisi@10", "Bobot aplikasi", "7,5", "MovieLens".
- No em dash in interface copy. No group identity in the UI.
- Minimum 44px tap targets, visible `:focus-visible`, no horizontal overflow at 390px.
- No backend algorithm changes. Only route view-data needed for the panel.

## Tasks

### Task 1: CSS cleanup

- Remove the duplicate `--line-dark` token and point its users at `--line`.
- Delete redundant `border-radius: 0`, duplicated section padding, and the `.method-list` block once the home list is gone.
- Merge shared link, table, and grid rules where behaviour is identical.
- Add styles for the recommendation picker and panel transition, plus overflow guards.

### Task 2: Template structure and copy

- Home: keep the hero and catalog rails. Replace the four-step method list with a short dark strip that links to the method page.
- Search, browse, movie: keep the pinned strings; rewrite supporting copy in plain Indonesian.
- Movie: wrap the score composition in a panel that can be swapped, add a picker button per recommendation, and keep the first film rendered on the server.
- Pass `breakdowns` for every recommendation from the route; keep `breakdown` for the first film.

### Task 3: Progressive panel

- Embed each film's breakdown as a JSON string in a `data-breakdown` attribute so strict `script-src 'self'` still applies.
- On click, fade the panel, replace labels, values, and `<progress>` values, then fade back in.
- Buttons stay hidden without JavaScript; the server-rendered first film remains the fallback.
- Update `aria-pressed`, the active list item, and a polite live region.

### Task 4: Verification

- Run `python -m pytest -q`.
- Start Flask, exercise home, single-title search, "Batman", browse filters, movie detail + panel, method page, and 404.
- Check 1440px and 390px with Playwright: no console errors, no broken posters, no horizontal scroll.
- Run the Impeccable detector over the changed files.
