# Flamme Rouge

A phone web app for following cycling: pro men, juniors, U23 and cyclo-cross. Coming races with favourites and win chances, riders to watch, results, and where last year's race was decided.

**Open it:** https://jeffmathieu.github.io/flamme-rouge/ (on a phone: Share, then Add to Home Screen)

- `site/` is the app: plain HTML, CSS and JavaScript.
- `collector/` gathers the calendar and results from the UCI and Belgian Cycling, works out the win chances and writes the files the app reads.
- `.github/workflows/update.yml` does that every day and publishes the result.

The win chances are calculated from past results. They are not betting odds.
