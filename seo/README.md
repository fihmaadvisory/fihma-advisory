# SEO reports

Runs in GitHub Actions (Actions tab). Nothing here is served on the website (blocked in `netlify.toml`).

| Workflow | When | What it sends to max@ and sam@ |
|---|---|---|
| SEO weekly report | Mondays ~7 AM ET | 90-day clicks/impressions chart, top searches that week, searches at positions 8-20 with the next step for each, top-5 rankings with few clicks, **next week's post** (topic picker), **posts slipping in Google** (post refresher), index status of posts from the last 60 days. Saves `weekly_latest.json` to the `seo-data` branch for the drafting agent |
| SEO blog index check | Daily ~8 AM ET | Only when a blog post's `datePublished` was 7 days ago: is it indexed, what to do if not, and the new-post checklist (3+ internal links, sitemap, canonical, one H1, title and description length) |
| SEO AI visibility check | Manual only (Grokbot runs the monthly tracker for free) | Runs the prompt list in `config.py` (3x on ChatGPT and Perplexity, 1x on Google AI Overviews) and reports how often each names or links Fihma, by topic, next to last month |
| SEO connection check | Manual | Tests every secret, sends nothing |

Every workflow can be run by hand from the Actions tab; tick **dry run** to get the email as a downloadable file instead of sending it.

## Secrets (repo Settings > Secrets and variables > Actions)

| Secret | Required | What |
|---|---|---|
| `GSC_SERVICE_ACCOUNT_JSON` | yes | Key file of the read-only service account, pasted whole |
| `GMAIL_APP_PASSWORD` | yes | Gmail app password (same one fihma-outbound uses) |
| `GMAIL_USER` | no | Gmail account that sends; default `maxfihma@gmail.com` |
| `GSC_SITE` | no | Search Console property; default `sc-domain:fihmaadvisory.com`. Use `https://fihmaadvisory.com/` if you made a URL-prefix property |
| `OPENAI_API_KEY`, `PERPLEXITY_API_KEY`, `SERPAPI_KEY` | no | Only if you ever want the API version of the AI check |

## New blog posts

The index check reads the `datePublished` in each post's BlogPosting JSON-LD, so every new post needs it (the existing posts have it), and needs adding to `sitemap.xml`. A test fails the PR if a post is missing from the sitemap.

## Changing things

Recipients, the AI-check searches, position range and timing are all in `seo/config.py`.

## Method

Built from the public `seo-audit` and `ai-seo` skills (github.com/coreyhaines31/marketingskills):

- **Positions 8-20** are the cheapest wins. Fix the existing page first (answer in the first lines, add the missing section, add internal links), then wait 3-4 weeks before changing it again. If two of your pages rank for one search, merge them.
- **AI answers vary run to run**, so each prompt runs several times and results are rates ("named 2/3"). The "Brand check" prompts are controls: if Fihma drops out of those, the engine changed, not your SEO.
- **The prompt list is versioned** (`PORTFOLIO_VERSION`). Bump it when you change `AI_PROMPTS`; months are only compared on the same version.
- Monthly AI results are saved to `ai_mentions_history.csv` on the `seo-data` branch. That branch only holds data; Netlify doesn't deploy it.
- ChatGPT search draws on Bing's index and Copilot runs on Bing, so the site should also be in Bing Webmaster Tools.

## Agents that use this data

- **Weekly post drafts** (Claude scheduled task, Mondays): reads `weekly_latest.json` on `seo-data` and opens a pull request with a draft post for the topic pick and refresh drafts for slipping posts.
- **Monthly site audit** (Claude scheduled task): runs the seo-audit checklist on the repo and opens a pull request with fixes.
- **AI search tracker** (Grokbot, 1st of the month): asks ChatGPT, Perplexity, Google and Grok the prompts in `config.py` and logs whether Fihma comes up.
