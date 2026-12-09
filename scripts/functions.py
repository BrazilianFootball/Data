import unicodedata
import re
import os

CLUB_STOPWORDS = {
    "saf",
    "sa",
    "fc",
    "ec",
    "futebol",
    "clube",
    "club",
    "esporte",
    "ltda",
    "bfc",
    "sociedade",
    "esportiva",
    "associacao",
    "desportiva",
    "me",
    "red",
    "bull",
}

CLUB_ALIASES = {"athletico": "atletico"}


def clear():
    """
    Clears the console screen.
    """

    os.system("clear")


def treat_time(time_string):
    """
    Parses a docket time, as '12:00 2T', '+4 2T', '+4:00 2T' or '45:00 INT'.

    Args:
        time_string (str): The time string.

    Returns:
        tuple: (half, minute, added). The half is 1 or 2. The minute is counted
            inside the half, with the added time after 45 (e.g. '+4 2T' is
            (2, 49, True)), and is None for substitutions in the interval
            ('INT'), which happen at the end of the first half. Added tells
            whether it happened in added time.
    """

    if "INT" in time_string:
        return 1, None, True

    half = 2 if "2T" in time_string else 1
    # a few dockets have garbage before the minute (e.g. '345:00 2T')
    minute = int(re.findall(r"\d+", time_string)[0][-2:])
    if "+" in time_string:
        return half, 45 + minute, True

    return half, minute, minute > 45


def catch_time(entry, change=False):
    """
    Finds the time of a goal, card or substitution of the docket.

    Args:
        entry (str): The goal, card or substitution string.
        change (bool): True if the entry is a substitution.

    Returns:
        tuple: The time string, as found in the entry, and its treat_time.
    """

    if change:
        if "1T" not in entry and "2T" not in entry and "INT" not in entry:
            entry = entry.replace(":00", ":00 2T")
        regex = r"\+?\d+:\d+\s*[0-9A-Z]+T"
    else:
        if "1T" not in entry and "2T" not in entry:
            if "3T" in entry:
                entry = entry.replace("3T", "2T")
            elif "0T" in entry:
                entry = entry.replace("0T", "1T")
        regex = r"\+*\d+:\d+\s*[A-Z0-9]+T|\+*\d+\s*\dT"

    time_string = re.findall(regex, entry)[0]
    return time_string, treat_time(time_string.replace("TT", "T"))


def time_order(time):
    """
    Sorting key of a time returned by treat_time.

    Args:
        time (tuple): The time, as returned by treat_time.

    Returns:
        tuple: The half and the minute, with the interval after the first half.
    """

    half, minute, _ = time
    return half, 1000 if minute is None else minute


def time_position(time, added_time):
    """
    Places a time returned by treat_time in the match's timeline, in minutes
    since the kickoff, counting the added time of the first half. A time after
    the end of its half (e.g. a card shown after the final whistle) is placed
    at the end of the half.

    Args:
        time (tuple): The time, as returned by treat_time.
        added_time (list): The added time of each half.

    Returns:
        int: The minute of the match.
    """

    half, minute, _ = time
    if half == 1:
        end = 45 + added_time[0]
        return end if minute is None else min(minute, end)

    return 45 + added_time[0] + min(minute, 45 + added_time[1])


def remove_stoppages(time, stoppages):
    """
    Takes the stoppages (e.g. a field invasion) out of a time returned by
    treat_time. The docket's minutes come from the referee's watch, which keeps
    running while the game is stopped, so a time after a stoppage is moved
    back by its duration, and a time during it is moved to its beginning.

    Args:
        time (tuple): The time, as returned by treat_time.
        stoppages (list): The stoppages, as dicts with the half ("Half"), the
            minute it began ("Minute") and its duration ("Duration").

    Returns:
        tuple: The time, as returned by treat_time, without the stoppages.
    """

    half, minute, added = time
    if minute is None:
        return time

    shift = 0
    for stoppage in stoppages:
        if stoppage["Half"] != half or minute <= stoppage["Minute"]:
            continue
        shift += min(minute - stoppage["Minute"], stoppage["Duration"])

    if shift == 0:
        return time

    minute -= shift
    return half, minute, minute > 45


def catch_added_time(text):
    """
    Extracts the added time of each half declared in the docket. When it is
    missing, it is taken from the start and the end of the half.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: The added time of the first and of the second half, in minutes.
    """

    added_time = []
    for half in ("1", "2"):
        declared = re.findall(
            rf"T[ée]rmino do {half}º Tempo:\s*\d{{2}}:\d{{2}}\s*Acr[ée]scimo:\s*(\d+|N[ãa]o Houve)",
            text,
        )
        if len(declared) > 0:
            added_time.append(int(declared[0]) if declared[0].isdigit() else 0)
            continue

        start = re.findall(
            rf"In[íi]cio (?:do )?{half}º Tempo:\s*(\d{{2}}):(\d{{2}})", text
        )
        end = re.findall(rf"T[ée]rmino do {half}º Tempo:\s*(\d{{2}}):(\d{{2}})", text)
        if len(start) == 0 or len(end) == 0:
            added_time.append(0)
            continue

        start = int(start[0][0]) * 60 + int(start[0][1])
        end = int(end[0][0]) * 60 + int(end[0][1])
        duration = (end - start) % (24 * 60) - 45
        added_time.append(duration if 0 <= duration <= 30 else 0)

    return added_time


def match_time(game, declared, stoppages=()):
    """
    Computes the added time of each half and the total time of a game. Each
    one is the greatest between the declared and the one implied by the goals
    and substitutions (e.g. a goal at '+5 2T' when 4 minutes were declared).
    Besides, every subgame (the time between two substitutions) lasts at least
    one minute: a substitution at '+4 2T' in a second half with 4 added minutes
    makes it last 5 minutes. The cards don't change the time, as they may be
    shown after the end of the half.

    Args:
        game (dict): The game, as in games.json.
        declared (list): The declared added time of each half, without the
            stoppages.
        stoppages (list): The game's stoppages (see remove_stoppages).

    Returns:
        tuple: The added time of each half (list) and the total time (int).
    """

    def times(entries, change=False):
        result = []
        for entry in entries:
            try:
                result.append(remove_stoppages(catch_time(entry, change)[1], stoppages))
            except (IndexError, ValueError):
                continue
        return result

    changes = times(game["Changes"], change=True)
    first, second = declared
    for half, minute, _ in changes + times(game["Goals"]):
        if minute is None:
            continue
        if half == 1:
            first = max(first, minute - 45)
        else:
            second = max(second, minute - 45)

    if any(t[1] is None or t[:2] == (2, 0) for t in changes):
        # the second half's first subgame begins after the first half's last
        for half, minute, _ in changes:
            if half == 1 and minute is not None:
                first = max(first, minute + 1 - 45)

    total = 90 + first + second
    if len(changes) > 0:
        last = max(time_position(t, [first, second]) for t in changes)
        total = max(total, last + 1)

    return [first, total - 90 - first], total


def treat_club(club):
    """
    Formats the club name by removing unnecessary words and characters.

    Args:
        club (str): The club name.

    Returns:
        str: The formatted club name.
    """

    # removing
    club = club.replace("Saf ", "")
    club = club.replace("SAF ", "")
    club = club.replace("S.a.f ", "")
    club = club.replace("S.A.F ", "")
    club = club.replace("S.a.f. ", "")
    club = club.replace("S.A.F. ", "")
    club = club.replace("Fc ", "")
    club = club.replace("FC ", "")
    club = club.replace("Futebol Clube ", "")
    club = club.replace("FUTEBOL CLUBE ", "")
    club = club.replace("F. C. ", "")
    club = club.replace("A.c. ", "")
    club = club.replace("Ltda ", "")
    club = club.replace("Associacao Desportiva ", "")
    club = club.replace("Esporte Clube ", "")
    club = club.replace("Sociedade Esportiva ", "")
    club = club.replace("-ap", "")
    club = club.replace("- Me ", "")
    club = club.replace("Acreano ", "")

    # adding special chars
    club = club.replace("Avai", "Avaí")
    club = club.replace("Goias", "Goiás")
    club = club.replace("Cuiaba", "Cuiabá")
    club = club.replace("America", "América")
    club = club.replace("Vitoria", "Vitória")
    club = club.replace("Atletico", "Atlético")
    club = club.replace("Confianca", "Confiança")
    club = club.replace("Sao Paulo", "São Paulo")
    club = club.replace("Sao Raimundo", "São Raimundo")

    # treating club names
    club = club.replace("- Vn ", "- VN ")
    club = club.replace("Sport Club do Recife", "Sport")
    club = club.replace("River Atlético Clube ", "Ríver ")
    club = club.replace("Moto Club de Sao Luis ", "Moto Club ")
    club = club.replace("Parana Clube", "Paraná")
    club = club.replace("Alvorada Club", "Maringá")
    club = club.replace("Clube Esportivo Operario Varzeagrandense", "Operário")
    club = club.replace("Clube de Regatas Brasil", "CRB")
    club = club.replace("CORITIBA FOOT-BALL CLUB", "Coritiba")
    club = club.replace("Clube Nautico Capibaribe", "Náutico")
    club = club.replace("Gremio Foot-ball Porto Alegrense", "Grêmio")
    club = club.replace("Clube Recreativo E Atlético Catalano", "CRAC")
    club = club.replace("Associacao Cultural Baraunas", "Baraúnas")
    club = club.replace("A.b.c. / RN", "ABC / RN")
    club = club.replace("Abc / RN", "ABC / RN")
    club = club.replace("AVAÍ / SC", "Avaí / SC")
    club = club.replace("A.s.a. / AL", "ASA / AL")
    club = club.replace("América de Natal / RN", "América / RN")
    club = club.replace("AMÉRICA / RN", "América / RN")
    club = club.replace("Atlético / MG", "Atlético Mineiro / MG")
    club = club.replace("ATLETICO / PR", "Athletico Paranaense / PR")
    club = club.replace("Atlético / PR", "Athletico Paranaense / PR")
    club = club.replace("Sobradinho (df) / DF", "Sobradinho / DF")
    club = club.replace("ÁGUIA NEGRA / MS", "Águia Negra / MS")
    club = club.replace("Aguia Negra / MS", "Águia Negra / MS")
    club = club.replace("Aguia / PA", "Águia de Marabá / PA")
    club = club.replace("Ypiranga Rs / RS", "Ypiranga / RS")
    club = club.replace("Villa Nova A.c. / MG", "Villa Nova / MG")
    club = club.replace("Veranopolis / RS", "Veranópolis / RS")
    club = club.replace("União / MT", "União de Rondonópolis / MT")
    club = club.replace("Ser Caxias / RS", "Caxias / RS")
    club = club.replace("Sampaio Correa / MA", "Sampaio Corrêa / MA")
    club = club.replace("SAMPAIO CORREA / MA", "Sampaio Corrêa / MA")
    club = club.replace("SANTOS / SP", "Santos / SP")
    club = club.replace("Bragantino / SP", "Red Bull Bragantino / SP")
    club = club.replace("Red Bull Red Bull", "Red Bull")
    club = club.replace("MURICI / AL", "Murici / AL")
    club = club.replace("River / PI", "Ríver / PI")
    club = club.replace("River A.c. / PI", "Ríver / PI")
    club = club.replace("RÍVER / PI", "Ríver / PI")
    club = club.replace("REAL NOROESTE / ES", "Real Noroeste / ES")
    club = club.replace("Real Noroeste Capixaba / ES", "Real Noroeste / ES")
    club = club.replace("PONTE PRETA / SP", "Ponte Preta / SP")
    club = club.replace("PIAUÍ / PI", "Piauí / PI")
    club = club.replace("Operario / PR", "Operário / PR")
    club = club.replace("Luziania / DF", "Luziânia / DF")
    club = club.replace("INDEPENDENTE / PA", "Independente / PA")
    club = club.replace("Independente Tucuruí / PA", "Independente / PA")
    club = club.replace("Guarany de Sobral / CE", "Guarany / CE")
    club = club.replace("Guarani de Juazeiro / CE", "Guarani / CE")
    club = club.replace("Crb / AL", "CRB / AL")
    club = club.replace("Criciuma / SC", "Criciúma / SC")
    club = club.replace("Csa / AL", "CSA / AL")
    club = club.replace("FIGUEIRENSE / SC", "Figueirense / SC")
    club = club.replace("FORTALEZA / CE", "Fortaleza / CE")
    club = club.replace("C. R. B. / AL", "CRB / AL")
    club = club.replace("C.r.a.c. / GO", "CRAC / GO")
    club = club.replace("C.r.b. / AL", "CRB / AL")
    club = club.replace("C.s.a. / AL", "CSA / AL")
    club = club.replace("CAXIAS / RS", "Caxias / RS")
    club = club.replace("CORITIBA / PR", "Coritiba / PR")
    club = club.replace("CRICIÚMA / SC", "Criciúma / SC")
    club = club.replace("Atlético Cearense / CE", "Atlético / CE")
    club = club.replace("Atlético Roraima / RR", "Atlético / RR")
    club = club.replace("BOTAFOGO / PB", "Botafogo / PB")
    club = club.replace("BOTAFOGO / RJ", "Botafogo / RJ")
    club = club.replace("Asa / AL", "ASA / AL")
    club = club.replace("A.s.s.u. / RN", "ASSU / RN")
    club = club.replace("Xv de Piracicaba / SP", "XV de Piracicaba / SP")
    club = club.replace("Urt / MG", "URT / MG")
    club = club.replace("Arapongas Esporte Clube / PR", "Arapongas / PR")
    club = club.replace("Jacobina Ec / BA", "Jacobina / BA")
    club = club.replace("Ge Juventus / SC", "Juventus / SC")
    club = club.replace("TREZE / PB", "Treze / PB")
    club = club.replace("S.francisco / PA", "S. Francisco / PA")
    club = club.replace("Pstc / PR", "PSTC / PR")
    club = club.replace("Prospera / SC", "Próspera / SC")
    club = club.replace("Marilia / SP", "Marília / SP")
    club = club.replace("Macae / RJ", "Macaé / RJ")
    club = club.replace("Macapa / AP", "Macapá / AP")
    club = club.replace("G.a.s / RR", "G.A.S. / RR")
    club = club.replace("Cse / AL", "CSE / AL")
    club = club.replace("Ca Patrocinense / MG", "Atlético Patrocinense / MG")
    club = club.replace("Atlético / GO", "Atlético Goianiense / GO")
    club = club.replace("Fortaleza Ec / CE", "Fortaleza / CE")
    club = club.replace("CORINTHIANS / SP", "Corinthians / SP")
    club = club = club.replace("Sport Recife / PE", "Sport / PE")

    return club


def normalize_club(club):
    """
    Normalizes a club name for loose comparisons: removes accents, the state
    (e.g. '/ SP'), punctuation and words like 'SAF' or 'Futebol Clube', joins
    acronyms (e.g. 'C.s.a.' as 'csa'), applies the aliases in CLUB_ALIASES and
    drops a last word cut by the docket (e.g. 'Fu' from 'Futebol').

    Args:
        club (str): The club name.

    Returns:
        str: The normalized club name.
    """

    club = unicodedata.normalize("NFKD", club).encode("ascii", "ignore").decode()
    club = re.sub(r"/\s*[A-Z]{2}\s*$", "", club.strip())
    tokens = []
    for token in re.findall(r"[a-z0-9]+", club.lower()):
        if len(token) == 1 and len(tokens) > 0 and tokens[-1][0] == "#":
            tokens[-1] += token
        elif len(token) == 1:
            tokens.append("#" + token)
        else:
            tokens.append(token)

    tokens = [token.lstrip("#") for token in tokens if len(token.lstrip("#")) > 1]
    tokens = [CLUB_ALIASES.get(token, token) for token in tokens]
    tokens = [token for token in tokens if token not in CLUB_STOPWORDS]
    if len(tokens) > 1 and any(
        word.startswith(tokens[-1]) for word in CLUB_STOPWORDS if word != tokens[-1]
    ):
        tokens = tokens[:-1]

    return " ".join(tokens)


def club_state(club):
    """
    Returns the state (e.g. 'SP') at the end of a club name, if there is one.

    Args:
        club (str): The club name.

    Returns:
        str: The state, or an empty string.
    """

    state = re.findall(r"/\s*([A-Z]{2})\s*$", club.strip())
    return state[0] if len(state) > 0 else ""


def identify_club(text, home, away, suffix=False):
    """
    Identifies which club, home or away, a docket entry refers to.

    The full club name (with its state) is looked for first. Otherwise the
    names are compared after normalize_club, accepting club names cut by the
    docket (e.g. 'Gremio Novorizontino - Saf...') or with extra words (e.g.
    'Leao do Vale - Cianorte Fu'). When both clubs match, the state in the
    text (if any) breaks the tie.

    Args:
        text (str): The club name, or the whole event if suffix is True.
        home (str): The home team's club name.
        away (str): The away team's club name.
        suffix (bool): If True, the club name is at the end of the text (as in
            goals and cards, where it comes after the player's name), and the
            club found closest to the end is preferred.

    Returns:
        str or None: The identified club, or None if it can't be identified.
    """

    if home in text and away not in text:
        return home
    if away in text and home not in text:
        return away

    state = club_state(text)
    tokens = normalize_club(text).split()
    starts = range(len(tokens) - 1, -1, -1) if suffix else [0]
    found = {}
    for club in (home, away):
        name = normalize_club(club)
        if len(name) == 0:
            continue
        for start in starts:
            candidate = " ".join(tokens[start:])
            same = candidate == name
            cut = len(candidate) >= 4 and name.startswith(candidate)
            longer = candidate.startswith(name + " ")
            if same or cut or longer:
                found[club] = start
                break

    if len(found) == 2 and found[home] != found[away]:
        return max(found, key=found.get)
    if len(found) == 2 and state != "":
        found = {club: found[club] for club in found if club_state(club) == state}

    return list(found)[0] if len(found) == 1 else None


def treat_round_35_sB(club):
    """
    Treats the club name specifically for round 35 of Campeonato Brasileiro - Série B in 2013.

    Args:
        club (str): The club name.

    Returns:
        str: The treated club name.
    """

    club = treat_club(club)
    club = club.replace("A.s.a. /  ", "ASA / AL")
    club = club.replace("Avaí / ", "Avaí / SC")
    club = club.replace("Boa /  ", "Boa / MG")
    club = club.replace("Paraná /  ", "Paraná / PR")
    club = club.replace("Figueirense /  ", "Figueirense / SC")
    club = club.replace("Guaratinguetá / ", "Guaratinguetá / SP")
    club = club.replace("Chapecoense / ", "Chapecoense / SC")
    club = club.replace("Ceará /  ", "Ceará / CE")
    club = club.replace("Sport / ", "Sport / PE")
    club = club.replace("A.b.c. / ", "ABC / RN")
    club = club.replace("Icasa / ", "Icasa / CE")
    club = club.replace("Palmeiras / ", "Palmeiras / SP")
    club = club.replace("Joinville /  ", "Joinville / SC")
    club = club.replace("São Caetano / ", "São Caetano / SP")
    club = club.replace("Bragantino /  ", "Red Bull Bragantino / SP")
    club = club.replace("Atlético /  ", "Atlético / GO")
    club = club.replace("Paysandu /  ", "Paysandu / PA")
    club = club.replace("Oeste / ", "Oeste / SP")

    return club


def catch_game_date(text):
    """
    Extracts the game date from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        str: The game date.
    """

    return re.findall(
        r"Data:\s*(\d{2}/\d{2}/\d{4})",
        text,
    )


def catch_game_time(text):
    """
    Extracts the game time from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        str: The game time.
    """

    return re.findall(
        r"Horário:\s*(\d{2}:\d{2})",
        text,
    )


def catch_game_stadium(text):
    """
    Extracts the game stadium from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        str: The game stadium.
    """

    return re.findall(
        r"Estádio:\s*(.+?)(?=\n|$)",
        text,
    )


def catch_teams(text):
    """
    Extracts the names of the teams from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: A list of tuples containing the home and away team names.
    """

    if "Campeonato: Campeonato Brasileiro - Série B / 2013 Rodada: 35 " in text:
        text = treat_round_35_sB(text)
    else:
        text = treat_club(text)
    return re.findall(
        "Jogo:\s*([a-zA-Z0-9À-ÿ\s\.\-]+\s*\/\s*[A-Z]{2})\s*X\s*([a-zA-Z0-9À-ÿ\s\.\-]+\s*\/\s*[A-Z]{2})",
        text,
    )


def final_result(text):
    """
    Extracts the final result of the match from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: A list of strings representing the final result.
    """

    result = re.findall("Resultado\s*Final:\s*(\d+\s*[xX]\s*\d+)", text)
    if len(result) == 0:
        result = re.findall("Resultado\s*do\s*2º\s*Tempo:\s*(\d+\s*[xX]\s*\d+)", text)

    return [r.upper() for r in result]


def catch_players(text):
    """
    Extracts the players' information from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: A list of tuples containing the player's information and the corresponding club.
    """

    club_1, club_2 = catch_teams(text)[0]
    club = club_1
    text = text[text.find("Relação de Jogadores") : text.find("Comissão Técnica")]
    goalkeepers = re.findall("CBF\n(\d+\D+[P|A|)|T|R]\s*\d{6})", text)
    for goalkeeper in goalkeepers:
        if "T(g)" in goalkeeper:
            continue
        text = text.replace(goalkeeper[-10:], goalkeeper[-10:].replace("TP", "T(g)P"))

    players = re.findall("\n(\d+.+[P|A|)|T|R]\s*\d{6})", text)
    for i in range(len(players)):
        if i > 0 and "T(g)" in players[i]:
            club = club_2
        players[i] = [players[i], club]

    if players[0][1] == players[-1][1]:
        numbers = []
        changed = False
        for i in range(len(players)):
            number = re.findall("\d+", players[i][0])[0]
            if len(number) == 3:
                if number[1] == "0":
                    number = number[2]
                else:
                    number = number[1:]

            if number in numbers and not changed:
                club = club_2
                numbers.append(club)
                changed = True

            numbers.append(number)
            players[i][1] = club

    return players


def treat_game_players(players, home, away):
    """
    Processes the list of players and their clubs to create a dictionary of game players.

    Args:
        players (list): A list of tuples representing players and their clubs.
        home (str): The home team's club name.
        away (str): The away team's club name.

    Returns:
        dict: A dictionary containing the game players, organized by club.
    """

    game_players = {home: {}, away: {}}
    for player in players:
        if player == list():
            continue
        player, club = player
        numbers = re.findall("\d+", player)
        shirt, cod = numbers[0], numbers[-1]
        game_players[club][shirt] = cod

    return game_players


def catch_yellow_cards(text):
    """
    Extracts the yellow cards information from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: A list of yellow cards strings.
    """
    text = text[text.find("Cartões Amarelos") : text.find("Cartões Vermelhos")]
    text = text.replace("'", "")
    # cards in the interval are written as '-INT'
    text = re.sub(r"(^|\n)\"?-\s*INT\s*", r"\g<1>45:00 INT", text)
    return re.findall(
        "\+*\d+[:\d+]*\s*(?:\dT|INT)\s*\d+\s*[a-zA-ZÀ-ÿ\-\. 0-9]+(?:\/[A-Z]{2})?",
        text,
    )


def catch_red_cards(text):
    """
    Extracts the red cards information from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: A list of red cards strings.
    """
    text = text[text.find("Cartões Vermelhos") : text.find("Ocorrências / Observações")]
    text = text.replace("'", "")
    # cards in the interval are written as '-INT'
    text = re.sub(r"(^|\n)\"?-\s*INT\s*", r"\g<1>45:00 INT", text)
    return re.findall(
        "\+*\d+[:\d+]*\s*(?:\dT|INT)\s*\d+\s*[a-zA-ZÀ-ÿ\-\. 0-9]+\/[A-Z]{2}", text
    )


def catch_goals(text):
    """
    Extracts the goal information from the given text.

    Args:
        text (str): The text containing the game information.

    Returns:
        list: A list of goal strings.
    """

    result = final_result(text)
    text = text[text.find("Gols") : text.find("Cartões Amarelos")]
    text = text.replace("'", "")
    if len(result) == 0:
        return []
    result = result[0].split()

    goals = re.findall(
        "\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*NR[a-zA-ZÀ-ÿ\-\. 0-9]+\/[A-Z]{2}", text
    )
    goals += re.findall(
        "\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*PN[a-zA-ZÀ-ÿ\-\. 0-9]+\/[A-Z]{2}", text
    )
    goals += re.findall(
        "\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*CT[a-zA-ZÀ-ÿ\-\. 0-9]+\/[A-Z]{2}", text
    )
    goals += re.findall(
        "\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*FT[a-zA-ZÀ-ÿ\-\. 0-9]+\/[A-Z]{2}", text
    )

    if len(goals) == int(result[0]) + int(result[-1]):
        return goals

    goals = re.findall("\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*NR[a-zA-ZÀ-ÿ\-\. 0-9]+", text)
    goals += re.findall("\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*PN[a-zA-ZÀ-ÿ\-\. 0-9]+", text)
    goals += re.findall("\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*CT[a-zA-ZÀ-ÿ\-\. 0-9]+", text)
    goals += re.findall("\+*\d+[:\d+]*\s*\dT\s*[\d+\s*]*FT[a-zA-ZÀ-ÿ\-\. 0-9]+", text)

    return goals


def treat_event(event, home, away, players=None):
    """
    Processes a single event string and determines the time and scoring team.
    When the event has no club (e.g. a truncated name), the club is the one of
    the roster's player with the event's shirt number and name.

    Args:
        event (str): The event string to be processed.
        home (str): The home team's club name.
        away (str): The away team's club name.
        players (list): The game's players, as in games.json. Optional.

    Returns:
        tuple: A tuple containing the time (str) and scoring team (str).
    """

    if " / " not in event:
        if " /" in event:
            event = event.replace(" /", " / ")
        elif "/ " in event:
            event = event.replace("/ ", " / ")
        elif "/" in event:
            event = event.replace("/", " / ")

    event = treat_club(event)
    _, time = catch_time(event)
    player_number = re.findall(
        "\d+:\d+\s*[A-Z0-9]+T\s*(\d+)|\+\d+\s*\dT\s*(\d+)", event
    )
    player_number = player_number[0] if len(player_number) > 0 else ("", "")
    player_number = player_number[0] if len(player_number[0]) > 0 else player_number[1]
    club = identify_club(event, home, away, suffix=True)
    if club is not None:
        return time, player_number, club

    if players is not None:
        name = re.findall(r"(?:\dT|INT)\s*\d+\s*(?:NR|PN|CT|FT)?\s*(.*)", event)
        name = normalize_club(name[0]).split()[:2] if len(name) > 0 else []
        clubs = set()
        for player in players:
            if len(player) < 2 or re.findall(r"\d+", player[0])[:1] != [player_number]:
                continue
            if len(name) > 0 and all(
                w in normalize_club(player[0]).split() for w in name
            ):
                clubs.add(player[1])
        if len(clubs) == 1 and list(clubs)[0] in (home, away):
            return time, player_number, list(clubs)[0]

    raise NotImplementedError(
        f"Couldn't parse event {event} in game between {home} and {away}"
    )


def treat_game_events(events, home, away, players=None):
    """
    Treats the game events list by applying the treat_event function to each event.
    Sorts the events list based on the time of each event.

    Args:
        events (list): A list of events in the string format.
        home (str): The name of the home team.
        away (str): The name of the away team.
        players (list): The game's players, as in games.json. Optional.

    Returns:
        list: The treated and sorted events list.
    """

    for i in range(len(events)):
        events[i] = treat_event(events[i], home, away, players)
    events = sorted(events, key=lambda x: time_order(x[0]))

    return events


def find_changes(text):
    """
    Finds and extracts the substitutions from the given text.

    Args:
        text (str): The text containing the substitutions.

    Returns:
        list: A list of substitution strings.
    """

    text = text[text.find("Substituições") :]
    # since 2024 halftime substitutions are written as "-INT" instead of "45:00 INT"
    text = re.sub(r"(^|\n)\"?-\s*INT\s*", r"\g<1>45:00 INT", text)
    text = treat_club(text)
    # "+M:SS" marks substitutions made in added time (e.g. "+4:00 2T")
    regex = "\+?\d{1,2}:\d{2}\s*\dT[a-zA-ZÀ-ÿ\-\.\s]+\/[A-Z]{2}\s*"
    regex += "\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\.\s]+\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\. ]+|"
    regex += "\+?\d{1,2}:\d{2}\s*[a-zA-ZÀ-ÿ\-\.\s]+\/[A-Z]{2}\s*"
    regex += "\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\.\s]+\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\. ]+|"
    regex += "\+?\d{1,2}:\d{2}\s*[a-zA-ZÀ-ÿ\-\.\s]+\s*"
    regex += "\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\.\s]+\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\. ]+|"
    regex += "\+?\d{1,2}:\d{2}\s*\dT\s*[a-zA-ZÀ-ÿ\-\.\s]+\s*"
    regex += "\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\.\s]+\d+\s*\-\s*[a-zA-ZÀ-ÿ\-\. ]+"
    subs = re.findall(regex, text)

    return subs


def treat_change(change, home, away):
    """
    Treats a single substitution change string by extracting relevant information.

    Args:
        change (str): The substitution change string.
        home (str): The name of the home team.
        away (str): The name of the away team.

    Returns:
        tuple: A tuple containing the treated substitution information in the format (club, time, player_in, player_out).
    """

    if " / " not in change:
        if " /" in change:
            change = change.replace(" /", " / ")
        elif "/ " in change:
            change = change.replace("/ ", " / ")
        elif "/" in change:
            change = change.replace("/", " / ")

    if "1T" not in change and "2T" not in change and "INT" not in change:
        change = change.replace(":00", ":00 2T")
    change = treat_club(change)
    time_string, time = catch_time(change, change=True)
    change = change[change.find(time_string) :]
    subs = re.findall("\d+", change[len(time_string) :])
    player_in, player_out = subs
    club = re.findall("T([a-zA-ZÀ-ÿ\s\.\-\/]+)\d", change)
    club = club[0].replace(".", "").strip() if len(club) > 0 else change
    identified = identify_club(club, home, away)
    if identified is None and club != change:
        identified = identify_club(change, home, away)
    if identified is not None:
        return identified, time, player_in, player_out

    return club, time, player_in, player_out


def treat_game_changes(changes, home, away):
    """
    Treats the game changes list by applying the treat_change function to each change.
    Sorts the changes list based on the time of each change.

    Args:
        changes (list): A list of substitution changes.
        home (str): The name of the home team.
        away (str): The name of the away team.

    Returns:
        list: The treated and sorted changes list.
    """

    for i in range(len(changes)):
        changes[i] = treat_change(changes[i], home, away)
    changes = sorted(changes, key=lambda x: time_order(x[1]))
    return changes
