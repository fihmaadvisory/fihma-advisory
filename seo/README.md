# SEO reports

Runs in GitHub Actions (Actions tab). Nothing here is served on the website (blocked in `netlify.toml`).

| Workflow | When | What it sends to max@ and sam@ |
|---|---|---|
| SEO weekly report | Mondays ~7 AM ET | 90-day clicks/impressions chart, top searches that week, searches at positions 8-20 to write posts for, index status of posts from the last 60 days |
| SEO blog index check | Daily ~8 AM ET | Only when a blog post's `datePublished` was 7 days ago: is it indexed, and what to do if not |
| SEO AI visibility check | 1st of each month | Whether ChatGPT, Perplexity and Google AI Overviews name or link Fihma for the searches in `config.py` |
| SEO connection check | Manual | Tests every secret, sends nothing |

Every workflow can be run by hand from the Actions tab; tick **dry run** to get the email as a downloadable file instead of sending it.

## Secrets (repo Settings > Secrets and variables > Actions)

| Secret | Required | What |
|---|---|---|
| `GSC_SERVICE_ACCOUNT_JSON` | yes | Key file of the read-only service account, pasted whole |
| `GMAIL_APP_PASSWORD` | yes | Gmail app password (same one fihma-outbound uses) |
| `GMAIL_USER` | no | Gmail account that sends; default `maxfihma@gmail.com` |
| `GSC_SITE` | no | Search Console property; default `sc-domain:fihmaadvisory.com`. Use `https://fihmaadvisory.com/` if you made a URL-prefix property |
| `OPENAI_API_KEY` | for ChatGPT check | OpenAI API key |
| `PERPLEXITY_API_KEY` | for Perplexity check | Perplexity API key |
| `SERPAPI_KEY` | for AI Overview check | SerpApi key |

## New blog posts

The index check reads the `datePublished` in each post's BlogPosting JSON-LD, so every new post needs it (the existing posts have it), and needs adding to `sitemap.xml`. A test fails the PR if a post is missing from the sitemap.

## Changing things

Recipients, the AI-check searches, position range and timing are all in `seo/config.py`.
