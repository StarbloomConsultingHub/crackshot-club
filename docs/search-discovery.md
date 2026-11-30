# Search and AI discovery

The canonical public origin is **https://22crackshot.com**. The site is plain HTML with no build step. Discovery files are committed alongside the pages and ship with an ordinary Vercel deployment from `site/`.

## Production and previews

`site/vercel.json` applies `X-Robots-Tag: noindex, nofollow` only when the request host is **not exactly `22crackshot.com`**, and separately to `/api/*` on every host. This keeps preview deployment URLs, custom staging hosts, and API responses out of search while allowing the public production pages to be indexed. There is deliberately no positive global `index` header that could conflict with more specific restrictions.

The same static `robots.txt` can be served on a preview. Its crawl rules allow public pages, while preview indexing is restricted by the HTTP header and the project's existing Vercel deployment protection. Do not restore a global `Disallow: /` in this shared file. Robots directives are crawler preferences, not authentication or privacy controls; membership/session authorization remains in the API.

The `www.22crackshot.com` host redirects permanently to the canonical apex, preserving the path. Existing `/cracker-count` redirects remain. Clean URLs omit `.html`, `index`, and trailing slashes except for the homepage.

## Files to maintain

| File or field | Purpose |
| --- | --- |
| `site/robots.txt` | Allows public crawling, excludes `/api/`, and advertises the production sitemap. The general crawler rule covers Googlebot, Bingbot, OAI-SearchBot and other compliant search crawlers. |
| `site/sitemap.xml` | Lists the 13 canonical content and entry pages. Omits the 404 page, API endpoints, redirects, duplicate URLs, and account/session data. The arcade lobby is the discovery entry for the games. |
| `site/llms.txt` | A short factual introduction and a curated map of the club, history, arcade, and resource pages. Optional guidance for systems that use it; it is not an indexing guarantee. |
| HTML canonical links | Identify each public page's preferred absolute production URL. The error page intentionally has no canonical. |
| HTML OpenGraph/Twitter metadata | Provides page-specific sharing information and absolute image URLs. |
| HTML JSON-LD | Describes the existing website, informal club, and pages without invented reviews, FAQs, people, or search features. |

The sitemap omits `lastmod` rather than inventing update dates. If dates are added later, use actual substantial page changes, not each deployment time. Do not add keyword-stuffed pages or structured data for content that is absent from the visible page.

The two playable routes, `/games/crackshot` and `/games/gallery`, retain their own canonical and sharing metadata. Their existing JavaScript sends fresh visitors to the arcade's age-confirmation flow, so the sitemap and `llms.txt` advertise `/games` instead of those playable routes. No crawler-specific age-gate bypass is used.

The club's 18+ entry prompt and age requirement remain. Do **not** add `<meta name="rating" content="adult">` to label that age requirement: Google interprets that tag as sexually explicit content for SafeSearch. This site does not use that classification.

## Before releasing a change

From the repository root:

```sh
python3 -m unittest discover -s tests/discovery -v
npm ci --prefix site
npm ci --prefix tests/club
npm test --prefix tests/club
git diff --check origin/main...HEAD
```

The `Site checks` GitHub Actions workflow runs the discovery and membership checks on pull requests and main-branch pushes. It does not deploy or merge anything. The tests exercise the production/preview header policy, crawler permissions, canonical/sitemap consistency, structured data, and reference links. They use no hosted database or credentials.

When adding a public HTML page, include its canonical and page metadata, add the same canonical URL to the sitemap, and add an appropriate reference to `llms.txt`. Run the checks before merging. Keep private/user-specific API output out of these files. For content changes, follow the desktop/mobile checks in [releasing.md](releasing.md) as well.

## Release and verification

Treat every merge or push to `main` as a production release request, and merge the reviewed PR only when ready to publish. The project's existing **Ignored Build Step** canceled the automatic preview during this change. That project setting is not changed by this PR, so do not assume a successful Git push means a deployment reached `READY`.

If Vercel cancels the intended release with **Canceled by Ignored Build Step**, select the deployment for the new reviewed `main` commit, choose **Redeploy**, and uncheck **Use project's Ignore Build Step** for that deployment. Confirm the intended project, commit and **Production** environment before releasing. Do not redeploy an older ready commit, which would omit the fix. This is a one-deployment choice; the standing project rule can remain in place. A manual preview is a separate test and does not release the custom domain.

This repository change does not itself submit URLs to search-engine accounts.

After the deployment is ready, check the public domain, not just its `vercel.app` deployment URL:

| Request | Expected result |
| --- | --- |
| `/`, `/hall`, `/gallery-hall`, `/gallery-atlas`, `/join` | HTTP 200; no `noindex` in response headers or HTML; canonical points to the corresponding `https://22crackshot.com` URL. |
| `/robots.txt` | HTTP 200; public crawling allowed; sitemap line points to the production sitemap. |
| `/sitemap.xml` | HTTP 200 with XML; all listed URLs resolve to their canonical pages. |
| `/llms.txt` | HTTP 200 with plain text; current public links. |
| `/api/club` | `X-Robots-Tag: noindex, nofollow`; existing API authorization and behavior unchanged. |
| A nonexistent page | HTTP 404 with the error template, not a successful homepage response. |
| `www.22crackshot.com/hall` | Permanent redirect to `https://22crackshot.com/hall`. |
| A protected preview URL | Existing Vercel authentication remains. When accessed with authorized preview access, content responses retain `noindex`. |

For example, inspect response headers with `curl -I https://22crackshot.com/hall` and the crawler policy with `curl https://22crackshot.com/robots.txt`. A preview should retain `noindex` even though its HTML canonical points to production.

Once the release is verified, submit `https://22crackshot.com/sitemap.xml` in the site's verified **Google Search Console** and **Bing Webmaster Tools** properties. Use Google's URL Inspection live test for the homepage and principal history pages, then request indexing. Account verification and sitemap submission must use the real owner accounts; no verification tokens are embedded in this repository. Search engines determine crawl timing, indexing, ranking, and citations. None is guaranteed by these files.

## Primary references

- [Vercel header and host conditions](https://vercel.com/docs/project-configuration/vercel-json#headers)
- [Vercel preview indexing behavior](https://vercel.com/docs/deployments/environments#are-vercel-preview-deployments-indexed-by-search-engines)
- [Vercel Ignored Build Step and redeploy options](https://vercel.com/docs/project-configuration/project-settings#ignored-build-step)
- [Google technical requirements](https://developers.google.com/search/docs/essentials/technical)
- [Google robots meta and HTTP headers](https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag)
- [Google canonical URLs](https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls)
- [Google supported metadata, including rating](https://developers.google.com/search/docs/crawling-indexing/special-tags)
- [OpenAI search and other crawlers](https://developers.openai.com/api/docs/bots)
- [The llms.txt proposal](https://llmstxt.org/)
