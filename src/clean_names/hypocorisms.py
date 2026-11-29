"""Shared hypocorism (nickname <-> canonical first name) tables.

Used in two directions:
- Forward (``canonicalize_first_name`` / ``canonical_names``): map nicknames
  like ``"Bob"`` -> ``"ROBERT"`` or ``"Pepe"`` -> ``"JOSE"`` for opt-in
  deduplication in ``clean-names``. Ambiguous nicknames (e.g. ``"Al"`` ->
  ``ALBERT`` / ``ALFRED``, ``"Pat"`` -> ``PATRICIA`` / ``PATRICK``,
  ``"Beto"`` -> ``ALBERTO`` / ``HUMBERTO`` / ``NORBERTO`` / ``ROBERTO``) are
  never silently collapsed.
- Reverse (``get_nicknames``): expand canonical names like ``"Elizabeth"`` ->
  ``("BETH", "BETSY", "BETTY", "LIZ", "LIZZIE")`` or ``"Francisco"`` ->
  ``("CURRO", "FRAN", "KIKO", "PACO", "PANCHO")`` for corpus search
  augmentation in ``search-names``.

Why curated instead of depending on ``carltonnorthern/nicknames`` or
``opensanctions/rigour``:
- ``carltonnorthern/nicknames`` (v1.0.1) contains noisy/archaic pairs that
  corrupt deduplication (e.g. ``Robert -> bill, billy, dobbin, hobkin``,
  ``Aaron -> erin``, ``David -> day``) and has near-zero Spanish coverage.
- ``opensanctions/rigour`` pulls in ``pyicu`` (native C++ ICU build) and
  merges cross-lingual cognates for sanctions-screening recall rather than
  high-precision hypocorisms.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from clean_names.hygiene import fold_to_ascii, normalize_unicode

# Split "Canonical - Nickname" on a spaced hyphen first so hyphenated names
# like "Mary-Jane - MJ" keep their internal hyphen intact.
_RE_MAPPING_SEP = re.compile(r"\s+-\s*|\s*-\s+")

_Entry = tuple[tuple[str, ...], tuple[str, ...]]

_ENGLISH_ENTRIES: tuple[_Entry, ...] = (
    (("ABIGAIL",), ("ABBY", "ABBIE")),
    (("ABRAHAM",), ("ABE",)),
    (("ALBERT",), ("AL", "BERT")),
    (("ALEXANDER",), ("AL", "ALEX", "XANDER")),
    (("ALEXANDRA",), ("ALEX", "LEXI", "LEXIE")),
    (("ALFRED",), ("AL", "FRED")),
    (("ALLISON", "ALISON"), ("ALLIE", "ALLY")),
    (("AMANDA",), ("MANDY",)),
    (("ANDREW",), ("ANDY", "DREW")),
    (("ANGELA",), ("ANGIE",)),
    (("ANTHONY",), ("TONY",)),
    (("ARTHUR",), ("ART", "ARTIE")),
    (("BARBARA",), ("BARB", "BARBIE")),
    (("BEATRICE",), ("BEA", "TRIXIE")),
    (("BENJAMIN",), ("BEN", "BENJI", "BENNY")),
    (("BERNARD",), ("BERNIE",)),
    (("BRADLEY",), ("BRAD",)),
    (("CALVIN",), ("CAL",)),
    (("CAMERON",), ("CAM",)),
    (("CARMICHAEL",), ("MIKE",)),
    (("CAROLINE", "CAROLYN"), ("CAROL", "CARRIE")),
    (("CATHERINE", "KATHERINE", "KATHRYN"), ("CATHY", "KATE", "KATIE", "KATHY")),
    (("CHARLES",), ("CHARLIE", "CHUCK")),
    (("CHARLOTTE",), ("CHARLIE", "LOTTIE")),
    (("CHESTER",), ("CHET",)),
    (("CHRISTINA", "CHRISTINE"), ("CHRIS", "CHRISTY", "TINA")),
    (("CHRISTOPHER",), ("CHRIS", "TOPHER")),
    (("CLIFFORD",), ("CLIFF",)),
    (("CLINTON",), ("CLINT",)),
    (("CURTIS",), ("CURT",)),
    (("CYNTHIA",), ("CINDY",)),
    (("DANIEL",), ("DAN", "DANNY")),
    (("DAVID",), ("DAVE", "DAVEY")),
    (("DEBORAH", "DEBRA"), ("DEB", "DEBBIE", "DEBBY")),
    (("DENNIS",), ("DENNY",)),
    (("DONALD",), ("DON", "DONNIE", "DONNY")),
    (("DOROTHY",), ("DOT", "DOTTIE")),
    (("DOUGLAS",), ("DOUG",)),
    (("DWIGHT",), ("IKE",)),
    (("EDWARD",), ("ED", "EDDIE", "EDDY", "NED", "TED", "TEDDY")),
    (("ELEANOR",), ("ELLIE", "NELL", "NELLIE")),
    (("ELIZABETH",), ("BETH", "BETSY", "BETTY", "ELIZA", "LIZ", "LIZZIE")),
    (("EMILY",), ("EM", "EMMY")),
    (("ERNEST",), ("ERNIE",)),
    (("EUGENE",), ("GENE",)),
    (("EVELYN",), ("EVIE",)),
    (("FRANCES",), ("FRAN", "FRANNIE")),
    (("FRANCIS",), ("FRAN", "FRANK", "FRANKIE")),
    (("FRANKLIN",), ("FRANK", "FRANKIE")),
    (("FREDERICK",), ("FRED", "FREDDIE", "FREDDY")),
    (("GABRIEL",), ("GABE",)),
    (("GEOFFREY", "JEFFREY"), ("GEOFF", "JEFF")),
    (("GERALD",), ("GERRY", "JERRY")),
    (("GILBERT",), ("GIL",)),
    (("GREGORY",), ("GREG",)),
    (("GWENDOLYN",), ("GWEN",)),
    (("HAROLD",), ("HAL", "HARRY")),
    (("HENRY",), ("HANK", "HARRY")),
    (("HERBERT",), ("HERB", "HERBIE")),
    (("HOWARD",), ("HOWIE",)),
    (("JACOB",), ("JAKE",)),
    (("JACQUELINE",), ("JACKIE",)),
    (("JAMES",), ("JAMIE", "JIM", "JIMMIE", "JIMMY")),
    (("JEFFERSON",), ("JEFF",)),
    (("JENNIFER",), ("JEN", "JENNA", "JENNI", "JENNY")),
    (("JEREMY",), ("JERRY",)),
    (("JESSICA",), ("JESS", "JESSIE")),
    (("JOHN",), ("JACK", "JOHNNY")),
    (("JONATHAN",), ("JON", "JONNY")),
    (("JOSEPH",), ("JOE", "JOEY")),
    (("JOSEPHINE",), ("JO", "JOSIE")),
    (("JOSHUA",), ("JOSH",)),
    (("JUDITH",), ("JUDY",)),
    (("KATHLEEN",), ("KATE", "KATHY", "KATIE")),
    (("KENNETH",), ("KEN", "KENNY")),
    (("KIMBERLY",), ("KIM", "KIMMY")),
    (("LAWRENCE", "LAURENCE"), ("LARRY",)),
    (("LEONARD",), ("LEN", "LENNY", "LEO")),
    (("LILLIAN",), ("LILY", "LIL")),
    (("LOUIS",), ("LOU", "LOUIE")),
    (("MADELINE", "MADELEINE"), ("MADDIE", "MADDY")),
    (("MARGARET",), ("MAGGIE", "MARGE", "MARGIE", "MEG", "PEG", "PEGGY")),
    (("MARTIN",), ("MARTY",)),
    (("MATTHEW", "MATHEW"), ("MATT", "MATTY")),
    (("MELISSA",), ("MEL", "MISSY")),
    (("MICHAEL",), ("MICK", "MICKEY", "MIKE", "MIKEY")),
    (("MICHELLE",), ("SHELLY",)),
    (("NATHAN", "NATHANIEL"), ("NATE",)),
    (("NICHOLAS", "NICOLAS"), ("NICK", "NICKY")),
    (("OLIVER",), ("OLLIE",)),
    (("PAMELA",), ("PAM",)),
    (("PATRICIA",), ("PAT", "PATTY", "TRISH", "TRISHA")),
    (("PATRICK",), ("PADDY", "PAT")),
    (("PETER",), ("PETE",)),
    (("PHILIP", "PHILLIP"), ("PHIL",)),
    (("RAYMOND",), ("RAY",)),
    (("REBECCA",), ("BECCA", "BECKY")),
    (("RICHARD",), ("DICK", "RICH", "RICHIE", "RICK", "RICKY")),
    (("ROBERT",), ("BOB", "BOBBY", "ROB", "ROBBIE", "ROBBY")),
    (("RONALD",), ("RON", "RONNIE", "RONNY")),
    (("RUDOLPH",), ("RUDY",)),
    (("RUSSELL",), ("RUSS",)),
    (("SAMANTHA",), ("SAM", "SAMMY")),
    (("SAMUEL",), ("SAM", "SAMMY")),
    (("SANDRA",), ("SANDY",)),
    (("SARAH",), ("SADIE", "SALLY")),
    (("STANLEY",), ("STAN",)),
    (("STEPHANIE",), ("STEPH",)),
    (("STEVEN", "STEPHEN", "STEVAN"), ("STEVE", "STEVIE")),
    (("SUSAN", "SUZANNE"), ("SUE", "SUSIE", "SUZY")),
    (("TERESA", "THERESA"), ("TERRY", "TESS", "TESSA")),
    (("THADDEUS",), ("THAD",)),
    (("THEODORE",), ("TED", "TEDDY", "THEO")),
    (("THOMAS",), ("TOM", "TOMMY")),
    (("TIMOTHY",), ("TIM", "TIMMY")),
    (("VALERIE",), ("VAL",)),
    (("VERNON",), ("VERN",)),
    (("VICTORIA",), ("TORI", "VICKI", "VICKY")),
    (("VINCENT",), ("VINCE", "VINNIE", "VINNY")),
    (("VIRGINIA",), ("GINNY",)),
    (("WALTER",), ("WALT", "WALLY")),
    (("WESLEY",), ("WES",)),
    (("WILLIAM",), ("BILL", "BILLY", "WILL", "WILLIE", "WILLY")),
    (("ZACHARY",), ("ZACH", "ZACK")),
)

_SPANISH_ENTRIES: tuple[_Entry, ...] = (
    (("AGUSTIN",), ("AGUS",)),
    (("ALBERTO",), ("BETO",)),
    (("ALEJANDRA",), ("ALE",)),
    (("ALEJANDRO",), ("ALE", "ALEX", "JANDRO")),
    (("ALFONSO",), ("PONCHO",)),
    (("ALICIA",), ("LICHA",)),
    (("ANTONIA",), ("TONI",)),
    (("ANTONIO",), ("TONI", "TONO")),
    (("ARTURO",), ("TURO",)),
    (("BEATRIZ",), ("BEA",)),
    (("CARLOS",), ("CARLITOS", "CHARLY")),
    (("CARMEN",), ("CARMELA", "MENCHU")),
    (("CAROLINA",), ("CARO",)),
    (("CATALINA",), ("CATA",)),
    (("CONCEPCION",), ("CONCHA", "CONCHITA")),
    (("CONSUELO",), ("CHELO",)),
    (("CRISTIAN", "CRISTOBAL"), ("CRIS",)),
    (("CRISTINA",), ("CRIS",)),
    (("DANIELA",), ("DANY",)),
    (("DOLORES",), ("LOLA", "LOLITA")),
    (("EDUARDO",), ("EDU", "LALO")),
    (("ENRIQUE",), ("KIKE", "QUIQUE")),
    (("ERNESTO",), ("NETO",)),
    (("ESTEBAN",), ("TEBAN",)),
    (("FEDERICO",), ("FEDE",)),
    (("FERNANDO",), ("FER", "NANDO")),
    (("FRANCISCO",), ("CURRO", "FRAN", "KIKO", "PACO", "PANCHO")),
    (("GABRIEL",), ("GABY",)),
    (("GABRIELA",), ("GABY",)),
    (("GRACIELA",), ("CHELA",)),
    (("GREGORIO",), ("GOYO",)),
    (("GUADALUPE",), ("LUPE", "LUPITA")),
    (("GUILLERMO",), ("MEMO",)),
    (("HUMBERTO",), ("BETO",)),
    (("IGNACIO",), ("NACHO",)),
    (("ISABEL",), ("CHABELA", "ISA")),
    (("JAVIER",), ("JAVI",)),
    (("JESUS",), ("CHUCHO", "CHUY", "SUSO")),
    (("JOAQUIN",), ("QUINO",)),
    (("JOSE",), ("CHEO", "CHEPE", "PEPE")),
    (("LETICIA",), ("LETY",)),
    (("LUIS",), ("LUCHO",)),
    (("MAGDALENA",), ("MAGDA", "MALENA")),
    (("MANUEL",), ("MANNY", "MANOLO")),
    (("MARGARITA",), ("MAGO",)),
    (("MERCEDES",), ("MECHE", "MERCHE")),
    (("MIGUEL",), ("MIGUE",)),
    (("MONICA",), ("MONI",)),
    (("NICOLAS",), ("NICO",)),
    (("NORBERTO",), ("BETO",)),
    (("PATRICIA",), ("PATY",)),
    (("PILAR",), ("PILI",)),
    (("RAFAEL",), ("RAFA",)),
    (("RAMON",), ("MONCHO",)),
    (("REFUGIO",), ("CUCO",)),
    (("ROBERTO",), ("BETO",)),
    (("RODOLFO",), ("FITO",)),
    (("ROSARIO",), ("CHARO", "CHAYO")),
    (("SALVADOR",), ("CHAVA",)),
    (("SANTIAGO",), ("SANTI",)),
    (("SEBASTIAN",), ("SEBAS",)),
    (("SERGIO",), ("CHECO",)),
    (("SOLEDAD",), ("CHOLE", "SOLE")),
    (("TERESA",), ("TERE",)),
    (("VERONICA",), ("VERO",)),
    (("VICENTE",), ("CHENTE",)),
)

_LANGUAGE_ENTRIES: Mapping[str, tuple[_Entry, ...]] = {
    "en": _ENGLISH_ENTRIES,
    "es": _SPANISH_ENTRIES,
}


def _norm_token(value: str) -> str:
    return fold_to_ascii(normalize_unicode(value)).strip().upper()


@dataclass(frozen=True, slots=True)
class HypocorismTable:
    """Bidirectional lookup table between canonical given names and nicknames."""

    canonical_to_nicknames: Mapping[str, tuple[str, ...]]
    nickname_to_canonicals: Mapping[str, tuple[str, ...]]

    @classmethod
    def from_pairs(
        cls,
        entries: Iterable[tuple[Iterable[str], Iterable[str]]],
    ) -> HypocorismTable:
        """Build a normalized bidirectional table from ``(canonicals, nicknames)``."""
        c2n: dict[str, set[str]] = defaultdict(set)
        n2c: dict[str, set[str]] = defaultdict(set)
        for canonicals, nicknames in entries:
            norm_cans = [_norm_token(c) for c in canonicals if _norm_token(c)]
            norm_nicks = [_norm_token(n) for n in nicknames if _norm_token(n)]
            for can in norm_cans:
                for nick in norm_nicks:
                    c2n[can].add(nick)
                    n2c[nick].add(can)
        return cls(
            canonical_to_nicknames={k: tuple(sorted(v)) for k, v in c2n.items()},
            nickname_to_canonicals={k: tuple(sorted(v)) for k, v in n2c.items()},
        )

    def nicknames_for(self, first_name: str) -> tuple[str, ...]:
        """Return known nicknames for a canonical first name (uppercase)."""
        return self.canonical_to_nicknames.get(_norm_token(first_name), ())

    def canonicals_for(self, nickname: str) -> tuple[str, ...]:
        """Return all canonical first names associated with a nickname."""
        return self.nickname_to_canonicals.get(_norm_token(nickname), ())

    def canonicalize(self, first_name: str) -> str:
        """Return unambiguous canonical name for a nickname, else uppercased input."""
        normalized = normalize_unicode(first_name).strip().upper()
        if not normalized:
            return ""
        ascii_key = _norm_token(first_name)
        if not ascii_key:
            return normalized
        candidates = self.nickname_to_canonicals.get(ascii_key, ())
        if len(candidates) == 1:
            return candidates[0]
        if ascii_key in self.canonical_to_nicknames:
            return ascii_key
        return normalized


ENGLISH_HYPOCORISMS = HypocorismTable.from_pairs(_ENGLISH_ENTRIES)
SPANISH_HYPOCORISMS = HypocorismTable.from_pairs(_SPANISH_ENTRIES)
DEFAULT_HYPOCORISMS = HypocorismTable.from_pairs((*_ENGLISH_ENTRIES, *_SPANISH_ENTRIES))


def get_hypocorism_table(
    languages: Sequence[str] = ("en", "es"),
) -> HypocorismTable:
    """Build a HypocorismTable for the requested language codes (``'en'``, ``'es'``)."""
    entries: list[_Entry] = []
    for lang in languages:
        key = lang.strip().lower()
        if key not in _LANGUAGE_ENTRIES:
            supported = ", ".join(sorted(_LANGUAGE_ENTRIES))
            raise ValueError(
                f"Unsupported hypocorism language {lang!r}. Supported: {supported}"
            )
        entries.extend(_LANGUAGE_ENTRIES[key])
    return HypocorismTable.from_pairs(entries)


def load_hypocorisms_csv(
    path: str | Path,
    *,
    dedup_only: bool = False,
    include_archaic: bool = False,
    languages: Sequence[str] | None = None,
) -> HypocorismTable:
    """Load the 14-column CSV produced by ``scripts/build_hypocorisms.py``.

    Args:
        path: Path to the pipeline-generated CSV.
        dedup_only: If ``True``, keep only rows marked ``dedup_safe=true``.
        include_archaic: If ``True``, include rows marked ``is_archaic=true``
            (useful for historical corpora); defaults to ``False``.
        languages: Optional language filter (e.g. ``("en", "es")``).

    Returns:
        Populated ``HypocorismTable`` matching the selected filters.
    """
    allowed_langs = (
        {lang.strip().lower() for lang in languages} if languages is not None else None
    )
    entries: list[tuple[list[str], list[str]]] = []
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            lang = (row.get("lang") or "").strip().lower()
            if allowed_langs is not None and lang not in allowed_langs:
                continue
            is_archaic = (row.get("is_archaic") or "").strip().lower() == "true"
            dedup_safe = (row.get("dedup_safe") or "").strip().lower() == "true"
            if is_archaic and not include_archaic:
                continue
            if dedup_only and not dedup_safe:
                continue
            can = (row.get("canonical_key") or row.get("canonical") or "").strip()
            var = (row.get("variant_key") or row.get("variant") or "").strip()
            if can and var:
                entries.append(([can], [var]))
    return HypocorismTable.from_pairs(entries)


def load_hypocorism_table(path: str | Path) -> HypocorismTable:
    """Load a ``Canonical1, Canonical2 - Nick1, Nick2`` file into a HypocorismTable."""
    entries: list[tuple[list[str], list[str]]] = []
    file_path = Path(path)
    with file_path.open(encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "-" not in line:
                continue
            parts = _RE_MAPPING_SEP.split(line, maxsplit=1)
            if len(parts) == 2:
                left, right = parts
            else:
                left, right = line.split("-", 1)
            canonicals = [part.strip() for part in left.split(",") if part.strip()]
            nicknames = [part.strip() for part in right.split(",") if part.strip()]
            if canonicals and nicknames:
                entries.append((canonicals, nicknames))
    return HypocorismTable.from_pairs(entries)


def get_nicknames(
    first_name: str,
    *,
    table: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> tuple[str, ...]:
    """Return known nicknames for a canonical first name."""
    return table.nicknames_for(first_name)


def canonical_names(
    nickname: str,
    *,
    table: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> tuple[str, ...]:
    """Return all canonical first names associated with a nickname."""
    return table.canonicals_for(nickname)


def canonicalize_first_name(
    first_name: str,
    *,
    table: HypocorismTable = DEFAULT_HYPOCORISMS,
) -> str:
    """Canonicalize an unambiguous nickname (e.g. ``'Bob'`` -> ``'ROBERT'``)."""
    return table.canonicalize(first_name)
