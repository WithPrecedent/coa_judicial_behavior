# Changelog

All notable changes to this project will be documented in this file.

<!-- insertion marker -->

## Unreleased

* With `method = "expected"`, the raw Ideology Score is the judge's points
  of agreement less the expected points, divided by the judge's number of
  opinions, so that it is a rate and not a count: a judge with twice the
  opinions, voting the same way, has the same score. The points are summed
  over all of the judge's interactions rather than averaged by level and
  case type.
* `add_idb_district` (new) fills in the court below and its docket number
  from the Federal Judicial Center's Integrated Database where the opinion
  gives none, before courtpy's `add_district_docket` finds the docket's
  judge. Many opinions in CourtListener from before 2018 come from sources
  without the opinion's opening. In the studied appeals of 2010 to 2026,
  the district judge's party was found for 69%, up from 43%: for 53% to
  62% of each year's appeals from 2010 to 2017 (up from 12% to 17%) and 77%
  to 89% from 2018 on (up from 58% to 82%). The study adds it to its
  coders, and its probit model now fits 338,695 of the 513,944 votes (66%,
  up from 40%).
* `drop_duplicate_decisions` (new) keeps one copy of each decision (a
  court's ruling on a docket on a day), the one that tells the most about
  it. CourtListener has about 11,500 of the 352,343 decisions of 2010 to
  2026 more than once (the court's own text and a copy from another
  source), whose votes counted twice. The study's wrangler applies it.
* The study's probit model (the "inference" worker) is the new
  `complete_case_fixest`, which fits amos's "fixest" to the votes that have
  every variable it uses, as the studies' models were fitted, and gives the
  dataset back every vote for the analyst (which imputes missing values).
  "fixest" alone stopped the study on real data, where an appeal from an
  agency has no district judge and the district judge of some appeals is
  not found. Its coefficients are in "complete_case_fixest_coefficients",
  and the votes it used and left out in "complete_case_fixest_rows".
* **Breaking:** `method = "expected"` is a new way to score ideology, and the
  default of `score_judges`, the "score_judges" technique, the `scores`
  command, and the study. Each agreement is worth 1 with a Republican
  appointee and -1 with a Democratic appointee (copanelists by voting
  alike, district judges by affirming). The judge's raw score is those
  points less the points that the judge's expected rates of agreement give.
  The expected rates come from logits, for criminal and civil cases
  separately, on the standard of review, the super-panel, courtpy's issue
  flags (tort, constitutional, contract, and IP), the judge, and the
  circuit. So the score is how differently a judge treats judges of each
  party than expected, whatever the mix of parties the judge sat with and
  reviewed. Its circuit adjustment (and that of activism and partisanship
  under this method) pools the traveling judges into one, and subtracts
  each circuit's whole differential by the judge's share of votes there
  (`circuit = "full"`). Otherwise it follows the 2013 article.
  `method = "typology"` and `method = "original"` are unchanged.
* The project depends on scikit-learn directly, for those logits.
* `code_district_judge` tries the names of the district judge in each of
  the columns of `DISTRICT_NAMES` that the cases have, in order: the names
  that the opinion gives ("district_judges"), and then the judges of the
  district docket that courtpy's `add_district_docket` finds
  ("lower_docket_initials_judge" and "lower_docket_judge"). Its `column`
  parameter is now `columns`.
* The project uses courtpy 0.7.0, and the study adds courtpy's
  `add_district_docket` before `code_district_judge`, with courtpy's new
  rules for the district judge and the court below. In a sample of 1,850
  appeals from district courts decided from 2016 to 2026, the district
  judge was found for 77%, up from 43%: from 0% to 89% in the Eleventh
  Circuit, 79% in the Tenth, 51% in the Fifth, and 72% in the D.C.
  Circuit, and from 3% to 86% in the Second. The coded appeals must be
  made again ("data/appeals.parquet") to have them.
* The project uses courtpy 0.6.1 and amos 0.11.0 (bobbie and chrisjen are
  already at their newest, 0.5.0).
* **Breaking:** the study downloads and parses the opinions with courtpy's
  `download_courtlistener` (its settings are
  `download_courtlistener_parameters`, with `method = "bulk"`), which saves
  them in "data/courtlistener" (it was "data/court_listener"). Its courts
  are courtpy's renamed group, "federal_geographic_circuits".
* **Breaking:** the study adds the president with courtpy's `add_executive`
  (`executive_name`, and the president's party as `executive_ideology`) in
  place of `add_politics`, which courtpy dropped.
* `code_district_judge` reads the panel's judges from courtpy's renamed
  columns, "judge_nid1", "judge_nid2", and so on.
* The tutorial uses courtpy's `download` command, which takes "--method" in
  place of the "bulk" and "api" subcommands.
* The project uses courtpy 0.4.0 and amos 0.10.1. pyarrow is no longer a
  direct dependency (amos brings it).
* **Breaking:** the rules that found the district judge, the origin of the
  appeal, immigration review, and two more deferential standards
  (`instructions/review.csv`) are part of courtpy's "federal" rulebook now,
  so the file and `RULEBOOK` are gone, and the study's settings name only
  "federal".
* The settings use courtpy's new names for its coders: `code_panels` (for
  `code_judges`) and `add_politics` (for `code_politics`).
* `coa-judicial-behavior` is courtpy's program (`courtpy.cli.main`) with
  this project's `scores` command added, so `coa-judicial-behavior judges`
  is courtpy's `judges` command (with its options, such as
  `--martin-quinn` and `--output`), coding careers with
  `instructions/careers.csv` by default.
* The scores, predictions, and votes use courtpy's helpers for tables of
  cases (`column_as_flags`, `flags_as_numbers`, `select_whole_cases`, and
  `split_cell`) and settings (`listify` and `to_bool`) in place of their own
  copies. A `train` query that does not select rows raises courtpy's
  `ValueError`, which names the query (courtpy 0.4.1).

## 0.0.1

* Created the repository from the `snickerdoodle` template.
* Added the four scores of Corey Rayburn Yung's studies of the judges of the
  federal courts of appeals (`score_judges`): ideology (2010), activism
  (2011), partisanship and independence (2012), with the 2013 revisions
  (`method = "typology"`, the default) or each score's first article
  (`method = "original"`), and their case-mix, super-panel, circuit, and
  scaling adjustments.
* Added the judging styles of *A Typology of Judging Styles* (`classify`), by
  Ward's cluster analysis, with the article's test that the styles are
  distinct.
* Added the variables for control and prediction (`add_predictors`) and the
  studies' probit tests of the scores (`validate_scores`), on votes left out
  of the scores.
* Added rules that find the district judge, the origin of the appeal,
  immigration review, and two more deferential standards in CourtListener
  opinions (`instructions/review.csv`), and rules that code the judges'
  careers (`instructions/careers.csv`).
* Added the techniques `code_review`, `code_district_judge`, and
  `review_votes`, the commands `judges` and `scores`, and the study
  `studies/judicial_behavior.toml`.
