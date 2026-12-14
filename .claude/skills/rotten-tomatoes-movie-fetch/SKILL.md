---
name: rotten-tomatoes-movie-fetch
description: Use when scraping Rotten Tomatoes scores, posters or years.
category: data-fetch
---

# Rotten Tomatoes movie data: release year comes from the movie page

Directive: take the release year from the movie's own page (`dateCreated` in its JSON-LD `Movie` block, or the "Release Date (Theaters)" row). Never take it from the list page's "Opened … / Streaming … " date, which is when the film reached theaters or streaming and can be a year later than the film. Example: The Housemaid is a 2025 film that started streaming in 2026.

- Movie page: `curl -sL -A "Mozilla/5.0" https://www.rottentomatoes.com/m/<slug>`. Parse the `<script type="application/ld+json">` blocks that contain `"Movie"`.
- List pages (Certified Fresh): each `<media-info-tile>` holds `slot="criticsScore"` (Tomatometer) and `slot="audienceScore"` (Popcorn).
- Posters: the `<rt-img src=…>` URL is a signed Flixster resize URL. Changing its `/WxH/v2/` segment (e.g. `320x480`) still returns 200 image/jpeg. Check each URL with `curl -o /dev/null -w "%{http_code}"` before the daemon depends on it.
- Cache the year per movie and refresh about daily; Rotten Tomatoes changes slowly.
