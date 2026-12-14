"""
MTN QuantRisk - EMERGING RISK module (separate from the news feed).

Pipeline (each step is its own function, easy to test on its own):
  1. scanner.scan_google_news()      Google News RSS per risk area, 7-day window, de-duplicated
  2. triggers.match_trigger()        trigger-event monitoring (phrases from the config)
  3-6. analysis.analyse_article()    AI: ONE risk label + relevance + summary + scenario +
                                     implications + actions; below the threshold -> discarded
  7. trends.compute_trends()         current vs previous period signal per risk area
  8. report.build_report()           data for the page and the PDF newsletter
     newsletter.create_newsletter()  MTN-themed PDF; included articles are never repeated

Orchestration: pipeline.run_scan() and pipeline.run_newsletter().
Manual run:    python -m app.scripts.run_emerging_risk --help
"""
