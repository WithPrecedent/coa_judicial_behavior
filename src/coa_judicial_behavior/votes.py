"""Turns coded appeals into the votes that the scores are computed from.

Each of the four scores in Yung's studies is computed from what he called the
"super-panel": the three judges of an appellate panel and the district judge
whose judgment they review. Each vote of an appellate judge has three
interactions with other judges (two with copanelists and one with the
district judge), and the scores turn on whether the judge agreed with each
of them, on the standard of review that the panel applied, and on the
parties of the presidents who appointed them.

courtpy finds most of what that needs: the judges of each panel and who
dissented or concurred (`code_panels` and its `vote_table`), whether the
decision reversed (`code_outcome`), whether the case is criminal
(`code_case_type`), and the standards of review (the `standard_...` flags of
courtpy's general rules, including substantial evidence and plain error).
courtpy's "review" rules (part of its "federal" rulebook) add the rest: the
district judge's name, whether the appeal came from a district court, and
immigration review (which the studies left out). Three techniques, which are added to the `amos`
library as soon as coa_judicial_behavior is imported, then put it together:

* `code_review` (an `amos.Munger`) sorts each case by the standard of review
  that it applied ("deferential", "non_deferential", or "unclear") and marks
  the cases that the studies left out (immigration and habeas corpus).
* `code_district_judge` (an `amos.Munger`) finds the district judge in the
  roster of judges, and adds the party of the president who appointed the
  judge.
* `review_votes` (an `amos.Shaper`) makes the table of votes, with one row
  for each judge on each case (courtpy's `vote_table`), and adds what each
  vote's super-panel was: the parties of the judge's two copanelists and of
  the district judge (the "alignment", such as "RR-D").

Contents:
    AddIdbDistrict: fills in the court below and its docket number from the
        Integrated Database where the opinion gives none.
    CodeDistrictJudge: finds the district judge whose judgment each case
        reviews.
    CodeReview: sorts each case by its standard of review and marks the
        cases that the studies left out.
    DISTRICT_NAMES: the columns of names of the district judge, in the order
        they are tried.
    DEFERENTIAL: the flags of the deferential standards of review.
    DropDuplicateDecisions: keeps one copy of each decision, the one that
        tells the most about it.
    NON_DEFERENTIAL: the flags of the nondeferential standards of review.
    ReviewVotes: makes the table of votes.
    STANDARDS: the categories of the standard of review.
    describe_panels: adds the super-panel of each vote to a table of votes.
    fill_from_idb: fills in the court below and its docket number from the
        Integrated Database's district court and docket of each case.
    vote_table: returns the table of votes.
    _DECISION_KEYS: the columns that identify a decision.
    _IDB_COLUMNS: the Integrated Database's columns that `AddIdbDistrict`
        reads.
    _IDB_PREFIX: what `AddIdbDistrict` puts before the database's columns
        while it reads them.

"""

from __future__ import annotations

import dataclasses
import pathlib
import re
import warnings
from collections.abc import Sequence
from typing import Any

import amos
import numpy as np
import pandas as pd
from courtpy import cases, courts, fjc_idb, judges, utilities

DEFERENTIAL: tuple[str, ...] = (
    'standard_clear_error', 'standard_abuse_disc', 'standard_arb_cap',
    'standard_substantial_evidence', 'standard_plain_error')
# The names of the district judge, from the most to the least trustworthy:
# those that the opinion gives (courtpy's "review" rules), the judge whose
# initials end the district docket number, and the judge that CourtListener's
# district docket names now (see courtpy's `add_district_docket`), who may
# have taken the case over after the decision appealed from.
DISTRICT_NAMES: tuple[str, ...] = (
    'district_judges', 'lower_docket_initials_judge', 'lower_docket_judge')
NON_DEFERENTIAL: tuple[str, ...] = ('standard_de_novo',)
STANDARDS: tuple[str, ...] = ('deferential', 'non_deferential', 'unclear')
# Habeas corpus and immigration cases were left out of the studies because
# their standards of review are unique (the deference of AEDPA, and the
# collateral review of the Board of Immigration Appeals).
_EXCLUDED: tuple[str, ...] = (
    'civil_habeas', 'civil_aedpa', 'civil_ina', 'civil_asylum',
    'review_immigration')
_DISTRICT_COURT: str = 'U.S. District Court'
# A decision is a court's ruling on a docket on a day. CourtListener can have
# it twice, from the court's own text and from another source.
_DECISION_KEYS: tuple[str, ...] = ('court_num', 'docket_number', 'date_filed')
_IDB_COLUMNS: tuple[str, ...] = ('district_of_origin', 'district_docket')
_IDB_PREFIX: str = '_idb_'
_PARTY_LETTERS: dict[int, str] = {-1: 'D', 1: 'R'}


@dataclasses.dataclass
class CodeReview(amos.Munger):
    """Sorts each case by its standard of review.

    Standards of review are the formal rules that tell an appellate court
    how much to defer to the court below, and the activism, partisanship,
    and ideology scores all compare what judges do under deferential and
    nondeferential standards. A case is "deferential" if the opinion names
    only deferential standards (clear error, abuse of discretion, arbitrary
    and capricious, substantial evidence, or plain error), "non_deferential"
    if it names only de novo review, and "unclear" if it names both or
    neither, which is how the studies sorted them. Adds:

    | Column | Meaning |
    | --- | --- |
    | `review_standard` | "deferential", "non_deferential", or "unclear". |
    | `review_deferential`, `review_de_novo` | Whether the standard is deferential, or de novo. |
    | `review_has_standard` | Whether the opinion names any standard of review (or uses words that announce one), as every case in the studies did. |
    | `review_excluded` | Whether the case is one that the studies left out: habeas corpus or immigration. |
    | `review_of_district` | Whether the case reviews a district court: the appeal came from one (or its judge was found), and it is not a petition to review an agency. |

    Needs the `standard_...` flags. Uses the columns that courtpy's "review"
    rules make, and the habeas and immigration flags of courtpy's civil
    rules, if they exist.

    """

    def munge(
        self,
        data: pd.DataFrame,
        deferential: Sequence[str] | str | None = None,
        non_deferential: Sequence[str] | str | None = None,
        excluded: Sequence[str] | str | None = None,
        **kwargs: Any) -> pd.DataFrame:
        """Sorts each case by its standard of review.

        Args:
            data: the parsed cases.
            deferential: names of the flags of deferential standards.
                Defaults to `None`, in which case they are `DEFERENTIAL`.
            non_deferential: names of the flags of nondeferential standards.
                Defaults to `None`, in which case they are `NON_DEFERENTIAL`.
            excluded: names of the flags of the cases to leave out. Defaults
                to `None`, in which case they are habeas corpus and
                immigration.
            **kwargs: not used.

        Raises:
            KeyError: if the cases have none of the flags of either kind of
                standard.

        Returns:
            The cases, with the new columns.

        """
        deferring = _any(data, utilities.listify(deferential) or DEFERENTIAL)
        novo = _any(data, utilities.listify(non_deferential) or NON_DEFERENTIAL)
        if deferring is None or novo is None:
            message = (
                f'{self.name!r} needs the flags of the standards of review '
                f'(such as "standard_de_novo"), which the federal rules of '
                f'courtpy make'
            )
            raise KeyError(message)
        standard = np.select(
            [deferring & ~novo, novo & ~deferring],
            ['deferential', 'non_deferential'], default = 'unclear')
        data['review_standard'] = pd.Series(
            standard, index = data.index, dtype = object)
        data['review_deferential'] = data['review_standard'] == 'deferential'
        data['review_de_novo'] = data['review_standard'] == 'non_deferential'
        named = _any(data, ['standard_named'])
        data['review_has_standard'] = (
            deferring | novo | (False if named is None else named))
        left_out = _any(data, utilities.listify(excluded) or _EXCLUDED)
        data['review_excluded'] = (
            pd.Series(False, index = data.index) if left_out is None
            else left_out)
        district = _any(data, ['review_district'])
        agency = _any(data, ['review_agency'])
        found = (
            data['district_judge_nid'].notna()
            if 'district_judge_nid' in data.columns else False)
        data['review_of_district'] = (
            (pd.Series(False, index = data.index) if district is None
             else district) | found) & ~(
                False if agency is None else agency)
        return data


@dataclasses.dataclass
class CodeDistrictJudge(amos.Munger):
    """Finds the district judge whose judgment each case reviews.

    Each name in the columns of `DISTRICT_NAMES` that the cases have is
    matched to a judge in a roster (see `courtpy.judges.Roster`), among the
    district judges of the case's circuit who were serving in its year: the
    names in "district_judges" (which courtpy's "review" rules find in the
    lines about the court appealed from), and then the judges of the
    district docket that courtpy's `add_district_docket` finds
    ("lower_docket_initials_judge" and "lower_docket_judge"). The first name
    that fits one judge is the district judge. A judge who also sat on the panel (as
    a district judge sitting by designation does) is not taken for the
    district judge. Adds:

    | Column | Meaning |
    | --- | --- |
    | `district_judge` | The district judge's name, as the roster reports it. |
    | `district_judge_nid` | The Federal Judicial Center's number for the judge. |
    | `district_party` | The party of the president who appointed the judge: -1 for a Democrat and 1 for a Republican. |
    | `district_{attribute}` | Each other attribute named in `attributes` (such as `district_jcs`, the judge's Judicial Common Space score). |

    Needs one of the columns of names, "court_num", and "year".

    """

    def munge(
        self,
        data: pd.DataFrame,
        roster: judges.Roster | pd.DataFrame | pathlib.Path | str | None = (
            None),
        columns: Sequence[str] | str | None = None,
        attributes: Sequence[str] | str | None = None,
        **kwargs: Any) -> pd.DataFrame:
        """Adds the district judge of each case.

        Args:
            data: the parsed cases.
            roster: a roster, the table of one, or the path of a saved one.
                Defaults to `None`, in which case the roster saved in
                "judges" in courtpy's data folder is used.
            columns: names of the columns with names of the district judge,
                in the order to try them. Defaults to `None`, for those of
                `DISTRICT_NAMES` that `data` has.
            attributes: names of the roster's columns to add, other than
                "party". Defaults to `None`, in which case "jcs" is added if
                the roster has it.
            **kwargs: not used.

        Raises:
            KeyError: if the cases lack a column that is needed.

        Returns:
            The cases, with the new columns.

        """
        chosen = [
            c for c in (utilities.listify(columns) or DISTRICT_NAMES)
            if c in data.columns]
        missing = [c for c in ('court_num', 'year') if c not in data.columns]
        if not chosen:
            missing.insert(0, 'district_judges')
        if missing:
            message = f'{self.name!r} needs the columns {missing}'
            raise KeyError(message)
        found = judges.Roster.create(roster)
        table = found.data
        if attributes is None:
            attributes = ['jcs'] if 'jcs' in table.columns else []
        wanted = ['party', *[
            a for a in utilities.listify(attributes) if a in table.columns]]
        district = table[table['court_type'] == _DISTRICT_COURT]
        circuits = {
            int(float(str(number))): judges.Roster(rows, grace = found.grace)
            for number, rows in district.groupby('circuit_num')}
        panels = _panel_nids(data)
        rows: list[dict[str, Any]] = []
        names = [
            [str(n) for cell in cells for n in cases.split_cell(cell)]
            for cells in zip(*(data[c] for c in chosen), strict = True)]
        for listed, court, year, panel in zip(
            names, data['court_num'], data['year'], panels, strict = True):
            rows.append(_district_judge(
                listed, circuits.get(_whole(court) or -1), _whole(year),
                panel, wanted))
        added = pd.DataFrame(rows, index = data.index)
        data['district_judge'] = added['district_judge'].astype(object)
        data['district_judge_nid'] = added['district_judge_nid'].astype(
            'Int64')
        for name in wanted:
            data[f'district_{name}'] = added[name].astype('float64')
        return data


@dataclasses.dataclass
class AddIdbDistrict(amos.Munger):
    """Fills in the court below and its docket number from the IDB.

    Many opinions that CourtListener has from before 2018 come from sources
    without the opinion's opening, which names the court appealed from, its
    docket number, and its judge, so the rules find none of them. The
    Federal Judicial Center's Integrated Database has the district court and
    docket number of every appeal from a district court. Each case is
    matched to its appeal there by courtpy's `add_idb`, and
    `fill_from_idb` fills in what the opinion does not give, so that
    courtpy's `add_district_docket` (which must come after) can find the
    judge of the district docket. It reads the database's yearly files in
    courtpy's data folder and, unless "download" is true, downloads none: if
    there are none, it warns and fills in nothing. It takes:

    | Parameter | Meaning |
    | --- | --- |
    | `source` | The database's table of appeals, or the path of a file of it, as `add_idb` takes it. Without it, the yearly files are read. |
    | `download` | Whether to download the yearly files that are missing. It is false unless set. |

    """

    def munge(
        self,
        data: pd.DataFrame,
        source: Any = None,
        download: Any = False,
        **kwargs: Any) -> pd.DataFrame:
        """Fills in the court below and its docket number from the database.

        Args:
            data: the parsed cases.
            source: the database's table of appeals, or the path of a file
                of it. Defaults to `None`, in which case the yearly files are
                read.
            download: whether to download the yearly files that are missing.
                Defaults to `False`.
            **kwargs: not used.

        Returns:
            The cases, with the court below and its docket number filled in
                and "lower_from_idb" (whether either was).

        """
        used = [
            c for c in (
                'court_num', 'court', 'docket_numbers', 'docket_number',
                'date_filed', 'year')
            if c in data.columns]
        try:
            merged = fjc_idb.AddIdb().apply(
                amos.Dataset.create(data[used].copy()),
                source = source, columns = list(_IDB_COLUMNS),
                prefix = _IDB_PREFIX, download = utilities.to_bool(download))
        except FileNotFoundError as error:
            warnings.warn(
                f'{self.name!r} found no files of the Integrated Database, '
                f'so it filled in nothing: {error}', stacklevel = 2)
            data['lower_from_idb'] = False
            return data
        found = merged.data
        return fill_from_idb(
            data, found[f'{_IDB_PREFIX}district_of_origin'],
            found[f'{_IDB_PREFIX}district_docket'])


@dataclasses.dataclass
class DropDuplicateDecisions(amos.Cleaner):
    """Keeps one copy of each decision, the one that tells the most about it.

    CourtListener has some decisions twice (the court's own text and a copy
    from another source, which may lack the opinion's opening), and their
    votes would count twice. A decision is a court's ruling on a docket on a
    day ("court_num", "docket_number", and "date_filed"). The copy kept is
    the first of these that has the most: the district judge's party, an
    appeal found to be from a district court, the court below, and the most
    words. A case without one of them (such as a case with no docket
    number) is kept, since it cannot be told apart from others.

    """

    def clean(
        self,
        data: pd.DataFrame,
        columns: Sequence[str] | str | None = None,
        **kwargs: Any) -> pd.DataFrame:
        """Returns the cases with one copy of each decision.

        Args:
            data: the cases.
            columns: the columns that identify a decision. Defaults to
                `None`, for "court_num", "docket_number", and "date_filed".
            **kwargs: not used.

        Raises:
            KeyError: if the cases lack one of `columns`.

        Returns:
            The cases, in their order, without the other copies.

        """
        keys = utilities.listify(columns) or list(_DECISION_KEYS)
        missing = [c for c in keys if c not in data.columns]
        if missing:
            message = f'{self.name!r} needs the columns {missing}'
            raise KeyError(message)
        rank = pd.DataFrame({
            'party': _known(data, 'district_party'),
            'district': cases.column_as_flags(data, 'review_district'),
            'court': _known(data, 'lower_court_name'),
            'words': pd.to_numeric(
                data['word_count'], errors = 'coerce').fillna(0)
            if 'word_count' in data.columns else 0.0}, index = data.index)
        order = rank.sort_values(
            ['party', 'district', 'court', 'words'], ascending = False,
            kind = 'stable').index
        identified = data[keys].notna().all(axis = 1)
        ranked = data.loc[order]
        ranked = ranked[identified.loc[order].to_numpy()]
        kept = ranked.drop_duplicates(keys, keep = 'first').index
        return data[data.index.isin(kept) | ~identified.to_numpy()]


@dataclasses.dataclass
class ReviewVotes(amos.Shaper):
    """Makes the table of votes, with one row for each judge on each case.

    The table is courtpy's table of votes (see `courtpy.judges.vote_table`)
    with the super-panel of each vote added (see `describe_panels`). It
    replaces the table of cases, so it comes after the techniques that code
    the cases and, like every shaper, before the data is split. Its
    "case_id" column should be the "groups" of a study, which keeps the
    judges of a case together.

    """

    def shape(
        self,
        data: pd.DataFrame,
        roster: judges.Roster | pd.DataFrame | pathlib.Path | str | None = (
            None),
        outcomes: Sequence[str] | str | None = None,
        **kwargs: Any) -> pd.DataFrame:
        """Returns a table with one row for each judge on each case.

        Args:
            data: the coded cases.
            roster: a roster, the table of one, or the path of a saved one.
                Defaults to `None`, in which case the roster saved in
                "judges" in courtpy's data folder is used.
            outcomes: names of the columns with the outcomes of the cases.
                Defaults to `None`, in which case they are the columns whose
                names start with "outcome_".
            **kwargs: not used.

        Returns:
            The table of votes.

        """
        return vote_table(
            data, roster, outcomes = utilities.listify(outcomes) or None)


def describe_panels(votes: pd.DataFrame) -> pd.DataFrame:
    """Adds the super-panel of each vote to a table of votes.

    Adds:

    | Column | Meaning |
    | --- | --- |
    | `colleagues_republican`, `colleagues_democratic` | How many of the judge's copanelists were appointed by Republican and Democratic presidents. |
    | `copanel` | The parties of the judge's two copanelists: "RR", "DR", or "DD" (missing unless there are two, both of known party). |
    | `alignment` | The copanelists and the district judge, as the studies wrote them: "RR-R", "RR-D", "DR-R", "DR-D", "DD-R", or "DD-D". Missing if any of them is unknown. |
    | `district_opposed` | Whether the district judge was appointed by a president of the other party than the judge's. Missing if either is unknown. |
    | `panel_unanimous` | Whether no judge of the case dissented. |

    Args:
        votes: a table of votes, with "case_id", "judge_party",
            "judge_dissented", and "district_party".

    Returns:
        The table, with the new columns.

    """
    party = pd.to_numeric(votes['judge_party'], errors = 'coerce')
    cases = votes['case_id']
    republican = (party == 1).groupby(cases).transform('sum') - (party == 1)
    democratic = (party == -1).groupby(cases).transform('sum') - (party == -1)
    known = republican + democratic
    votes['colleagues_republican'] = republican.astype('int64')
    votes['colleagues_democratic'] = democratic.astype('int64')
    copanel = pd.Series(
        np.select(
            [republican == 2, (republican == 1) & (democratic == 1),
             democratic == 2],
            ['RR', 'DR', 'DD'], default = ''),
        index = votes.index)
    copanel = copanel.where(known == 2).replace('', pd.NA)
    votes['copanel'] = copanel.astype(object)
    district = pd.to_numeric(votes['district_party'], errors = 'coerce')
    letters = district.map(_PARTY_LETTERS)
    votes['alignment'] = (copanel + '-' + letters).where(
        copanel.notna() & letters.notna()).astype(object)
    votes['district_opposed'] = (district != party).astype('boolean').where(
        district.notna() & party.notna())
    dissents = votes['judge_dissented'].astype(bool).groupby(cases).transform(
        'sum')
    votes['panel_unanimous'] = dissents == 0
    return votes


def vote_table(
    data: pd.DataFrame,
    roster: judges.Roster | pd.DataFrame | pathlib.Path | str | None = None,
    *,
    outcomes: Sequence[str] | None = None) -> pd.DataFrame:
    """Returns the table of votes, with each vote's super-panel.

    Args:
        data: the coded cases, which need what `courtpy.judges.vote_table`
            needs and "district_party" (from `code_district_judge`).
        roster: a roster, the table of one, or the path of a saved one.
            Defaults to `None`, in which case the roster saved in "judges"
            in courtpy's data folder is used.
        outcomes: names of the columns with the outcomes of the cases.
            Defaults to `None`, in which case they are the columns whose
            names start with "outcome_".

    Returns:
        The table, labeled by "vote_id".

    """
    if 'district_party' not in data.columns:
        data = data.assign(district_party = np.nan)
    votes = judges.vote_table(data, roster, outcomes = outcomes)
    return describe_panels(votes)


def fill_from_idb(
    data: pd.DataFrame,
    origins: pd.Series,
    dockets: pd.Series) -> pd.DataFrame:
    """Fills in the court below and its docket number from the IDB.

    A case whose opinion gives no court below ("lower_court_name") gets the
    district court that the Integrated Database names (and its number,
    "lower_court_num"). A case whose opinion gives no docket number there
    ("lower_docket") gets the database's, written as a docket number of the
    case's type ("10-cr-01870" for a criminal case), if its court below is
    the database's. The database's docket numbers are the year's two digits
    and five of the number, as CourtListener's cores of district docket
    numbers are.

    Args:
        data: the cases.
        origins: the database's name of each case's district court (such
            as "District of Utah"), in the order of `data`.
        dockets: the database's docket number of each case in that court
            (such as "1001870"), in the order of `data`.

    Returns:
        The cases, with the court below and its docket number filled in and
            "lower_from_idb" (whether either was).

    """
    table = courts.court_table()
    numbers = dict(zip(
        table['court'].astype(str), table['court_num'], strict = True))
    named = [_idb_court(origin) for origin in origins]
    court = [name if name in numbers else None for name in named]
    criminal = cases.column_as_flags(data, 'type_criminal').to_numpy()
    docket = [
        _idb_docket(value, 'cr' if is_criminal else 'cv')
        for value, is_criminal in zip(dockets, criminal, strict = True)]
    lower = (
        data['lower_court_name'].astype(object).tolist()
        if 'lower_court_name' in data.columns else [None] * len(data))
    given = (
        data['lower_docket'].astype(object).tolist()
        if 'lower_docket' in data.columns else [None] * len(data))
    new_court, new_docket, filled = [], [], []
    for old, idb, old_docket, idb_docket in zip(
            lower, court, given, docket, strict = True):
        has_court = isinstance(old, str) and bool(old)
        chosen = old if has_court else idb
        use_docket = (
            not (isinstance(old_docket, str) and old_docket)
            and idb_docket is not None and idb is not None
            and chosen == idb)
        new_court.append(chosen)
        new_docket.append(idb_docket if use_docket else old_docket)
        filled.append((not has_court and idb is not None) or use_docket)
    data['lower_court_name'] = pd.array(new_court, dtype = object)
    data['lower_court_num'] = pd.array(
        [numbers.get(c) if isinstance(c, str) else None for c in new_court],
        dtype = 'Int64')
    data['lower_docket'] = pd.array(new_docket, dtype = object)
    data['lower_from_idb'] = filled
    return data


""" Private Functions """


def _any(data: pd.DataFrame, columns: Sequence[str]) -> pd.Series | None:
    """Returns whether any of the flags that the cases have is true.

    Args:
        data: the cases.
        columns: names of flags.

    Returns:
        Whether any of `columns` that `data` has is true in each case, or
            `None` if it has none of them.

    """
    present = [c for c in columns if c in data.columns]
    if not present:
        return None
    flags = pd.concat(
        [cases.column_as_flags(data, c) for c in present], axis = 1)
    return flags.any(axis = 1)


def _district_judge(
    names: list[str],
    roster: judges.Roster | None,
    year: int | None,
    panel: set[int],
    attributes: Sequence[str]) -> dict[str, Any]:
    """Returns the district judge that the names of a case refer to.

    Args:
        names: the names, as the opinion writes them.
        roster: the district judges of the case's circuit, or `None` if
            there are none.
        year: the year of the case, or `None`.
        panel: the numbers of the judges of the case's panel.
        attributes: the roster's columns to return.

    Returns:
        The judge's name ("district_judge"), number ("district_judge_nid"),
            and `attributes`, all missing if no judge is found.

    """
    empty: dict[str, Any] = {
        'district_judge': None, 'district_judge_nid': pd.NA,
        **dict.fromkeys(attributes, np.nan)}
    if roster is None:
        return empty
    for name in names:
        row = roster.match(name, None, year)
        if row is None:
            continue
        nid = roster.nids([row])[0]
        if nid in panel:
            continue
        values = roster.data.iloc[row]
        return {
            'district_judge': roster.names([row])[0],
            'district_judge_nid': nid,
            **{a: pd.to_numeric(values[a], errors = 'coerce')
               for a in attributes}}
    return empty


def _idb_court(origin: Any) -> str | None:
    """Returns courtpy's name for a district that the IDB names.

    Args:
        origin: the database's name, such as "District of Utah".

    Returns:
        courtpy's name, such as "district_of_utah", or `None`.

    """
    if not isinstance(origin, str) or not origin.strip():
        return None
    return re.sub(r'[^a-z]+', '_', origin.lower()).strip('_')


def _idb_docket(value: Any, kind: str) -> str | None:
    """Returns the IDB's district docket number as a docket number.

    Args:
        value: the database's number, the year's two digits and five of the
            number (such as "1001870" or 1001870).
        kind: the type of case, "cr" or "cv".

    Returns:
        The docket number, such as "10-cr-01870", or `None`.

    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    text = str(value).strip()
    if re.fullmatch(r'\d+\.0', text):
        text = text[:-2]
    if not re.fullmatch(r'\d{6,7}', text):
        return None
    text = text.zfill(7)
    return f'{text[:2]}-{kind}-{text[2:]}'


def _known(data: pd.DataFrame, column: str) -> pd.Series:
    """Returns whether each row has a value in a column.

    Args:
        data: the rows.
        column: the column.

    Returns:
        Whether each row has a value, which is false for every row if
            `data` lacks the column.

    """
    if column not in data.columns:
        return pd.Series(False, index = data.index)
    return data[column].notna()


def _panel_nids(data: pd.DataFrame) -> list[set[int]]:
    """Returns the numbers of the judges of each case's panel.

    Args:
        data: the cases, with the "judge_nid1", "judge_nid2", ... columns
            that `code_panels` makes, if it was applied.

    Returns:
        The numbers of each case's judges who were found, which are empty
            for every case if `code_panels` was not applied.

    """
    columns = [
        c for c in data.columns if re.fullmatch(r'judge_nid\d+', str(c))]
    if not columns:
        return [set() for _ in range(len(data))]
    numbers = data[columns].apply(pd.to_numeric, errors = 'coerce')
    return [
        {int(v) for v in row if not np.isnan(v)}
        for row in numbers.to_numpy(dtype = 'float64')]


def _whole(value: Any) -> int | None:
    """Returns a value as a whole number, or `None` if it is missing.

    Args:
        value: a number, or text of one.

    Returns:
        The number, or `None`.

    """
    number = pd.to_numeric(value, errors = 'coerce')
    return None if pd.isna(number) else int(number)
