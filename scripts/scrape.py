from multiprocessing import Process
from functions import clear, catch_goals, catch_players, catch_red_cards
from functions import catch_game_date, catch_game_time, catch_game_stadium
from functions import catch_teams, catch_yellow_cards, final_result
from functions import find_changes, treat_game_changes, treat_game_events
from functions import treat_game_players, catch_added_time, match_time
from functions import time_position, remove_stoppages
from glob import glob
from io import BytesIO
from time import time
import warnings
import requests
import json
import csv
import os
import re

from PyPDF2 import PdfReader

warnings.filterwarnings("ignore")


def make_directories(competitions, min_year, max_year):
    """
    Creates directories for storing PDF and CSV files for each competition and year.

    Args:
        competitions (list): A list of competition names and codes in the format [(name, code)].
        min_year (int): The minimum year.
        max_year (int): The maximum year.
    """

    if "processed" not in os.listdir():
        os.mkdir("processed")
    if "raw" not in os.listdir():
        os.mkdir("raw")
    os.chdir("raw")
    for competition in competitions:
        name = competition[0]
        if name not in os.listdir():
            os.mkdir(name)
        os.chdir(name)
        for year in range(min_year, max_year + 1):
            year = str(year)
            if year not in os.listdir():
                os.mkdir(year)
            os.chdir(year)
            if "PDFs" not in os.listdir():
                os.mkdir("PDFs")
            if "CSVs" not in os.listdir():
                os.mkdir("CSVs")
            os.chdir("..")

        os.chdir("..")
    os.chdir("..")


def extract_games(competition, cod, year, files):
    """
    Extracts games data from PDF files and saves them as PDF and CSV files.

    Args:
        competition (str): The name of the competition.
        cod (str): The code of the competition.
        year (int): The year of the games.
        files (list): A list of existing file paths.
    """

    count_end = 0
    game = 0
    while True:
        game += 1
        if count_end == 40:
            break
        try:
            name = f"./raw/{competition}/{year}/PDFs/{str(game).zfill(3)}.pdf"
            if name.replace("PDFs", "CSVs").replace("pdf", "csv") in files:
                count_end = 0
                continue

            pdf = get_pdf(
                f"https://conteudo.cbf.com.br/sumulas/{year}/{cod}{game}se.pdf"
            )
            if b"File or directory not found" in pdf:
                count_end += 1
                continue

            with open(name, "wb") as f:
                f.write(pdf)
                count_end = 0

            reader = read_pdf(pdf)
            doc = []
            for i in range(len(reader.pages)):
                page = reader.pages[i]
                doc += page.extract_text().split("\n")

            for i in range(len(doc)):
                doc[i] = [doc[i]]
            name = name.replace("PDFs", "CSVs")
            name = name.replace("pdf", "csv")
            with open(name, "w") as f:
                write = csv.writer(f)
                write.writerows(doc)

        except Exception as e:
            print(e)
            pass


def read_pdf(content):
    """
    Reads a PDF, ignoring anything after its last complete trailer: some
    dockets end with a broken one (e.g. 'ef\\n43390\\n%%EOF'), which PyPDF2 can't
    read.

    Args:
        content (bytes): The content of the PDF file.

    Returns:
        PdfReader: The PDF reader.
    """

    ends = [m.end() for m in re.finditer(rb"startxref\s+\d+\s+%%EOF", content)]
    if len(ends) > 0:
        content = content[: ends[-1]]

    return PdfReader(BytesIO(content))


def get_pdf(url):
    """
    Retrieves the content of a PDF file from the specified URL.

    Args:
        url (str): The URL of the PDF file.

    Returns:
        bytes: The content of the PDF file.
    """

    return requests.get(url, verify=False).content


def scrape(competitions, min_year, max_year, files, max_time=60, cleaning=True):
    """
    Scrapes games data from websites and saves them as PDF and CSV files.

    Args:
        competitions (list): A list of competition names and codes in the format [(name, code)].
        min_year (int): The minimum year.
        max_year (int): The maximum year.
        files (list): A list of existing file paths.
        max_time (int): The maximum time (in seconds) to wait for each scraping process. Defaults to 600 seconds.
        cleaning (bool): Flag indicating whether to clear the console output before scraping. Defaults to True.
    """

    for competition in competitions:
        competition, cod = competition
        for year in range(min_year, max_year + 1):
            if cleaning:
                clear()
            print(f'Beggining scrape of {competition.replace("_", " ")} {year}')
            start_scrape = time()
            year = str(year)
            p = Process(target=extract_games, args=(competition, cod, year, files))
            p.start()
            p.join(max_time)
            p.terminate()

            end_scrape = time()
            if end_scrape - start_scrape > max_time:
                print("Finished due timeout")


def add_match_time(game, declared, adjustments=None):
    """
    Adds the added time of each half and the total time to a game (see
    functions.match_time), right after its result.

    Args:
        game (dict): The game, as in games.json.
        declared (list): The added time of each half declared in the docket.
        adjustments (dict): The game's manual entry in exceptions.json, which
            may fix the declared added time ("Added time") or list the game's
            stoppages ("Stoppages", see functions.remove_stoppages). Optional.

    Returns:
        dict: The game with the "Added time" and "Total time" keys, and the
            "Stoppages" one when it had any.
    """

    adjustments = adjustments or dict()
    declared = list(adjustments.get("Added time", declared))
    stoppages = adjustments.get("Stoppages", [])
    for stoppage in stoppages:
        half = stoppage["Half"] - 1
        declared[half] = max(0, declared[half] - stoppage["Duration"])

    added_time, total_time = match_time(game, declared, stoppages)
    result = dict()
    for key, value in game.items():
        if key in ("Added time", "Total time", "Stoppages", "Note"):
            continue
        result[key] = value
        if key == "Result":
            result["Added time"] = added_time
            result["Total time"] = total_time
            if len(stoppages) > 0:
                result["Stoppages"] = stoppages

    return result


def extract(competitions, min_year, max_year, cleaning=True):
    """
    Extracts game data from CSV files and generates summary files for each competition and year.

    Args:
        competitions (list): A list of competition names and codes in the format [(name, code)].
        min_year (int): The minimum year.
        max_year (int): The maximum year.
        cleaning (bool): Flag indicating whether to clear the console output before extracting. Defaults to True.

    Returns:
        int: The total number of extraction failures.
    """

    # manual entries: a whole game (with its players), which replaces the
    # docket, or adjustments to the data read from the docket
    with open("../auxiliary/exceptions.json", "r") as f:
        exceptions = json.load(f)

    errors = list()
    cont_fail = 0
    for competition in competitions:
        if competition not in exceptions:
            exceptions[competition] = dict()
        competition = competition[0]
        for year in range(min_year, max_year + 1):
            if str(year) not in exceptions[competition]:
                exceptions[competition][str(year)] = dict()
            if cleaning:
                clear()
            year = str(year)
            print(f'Beggining extract of {competition.replace("_", " ")} {year}')
            games = {}
            count_end = 0
            if f"{competition}_{year}_games.json" in os.listdir("./processed/"):
                files = glob(f"./raw/{competition}/{year}/CSVs/*.csv")
                if len(files) == 0:
                    continue
                latest_file = max(
                    files + ["../auxiliary/exceptions.json"], key=os.path.getmtime
                )
                mod_time = os.path.getmtime(latest_file)
                if mod_time < os.path.getmtime(
                    f"./processed/{competition}_{year}_games.json"
                ):
                    continue

            summary = [["Game", "Home", "Away", "Date", "Time", "Stadium"]]
            game = 0
            while True:
                game += 1
                entry = exceptions[competition][year].get(str(game).zfill(3))
                if entry is not None and (entry == {} or "Players" in entry):
                    if entry != {}:
                        try:
                            with open(
                                f"./raw/{competition}/{year}/CSVs/{str(game).zfill(3)}.csv"
                            ) as f:
                                declared = catch_added_time(f.read())
                        except FileNotFoundError:
                            declared = [0, 0]
                        games[str(game).zfill(3)] = add_match_time(
                            entry, declared, entry
                        )
                        summary.append(
                            [
                                str(game).zfill(3),
                                games[str(game).zfill(3)]["Home"],
                                games[str(game).zfill(3)]["Away"],
                                games[str(game).zfill(3)]["Date"],
                                games[str(game).zfill(3)]["Time"],
                                games[str(game).zfill(3)]["Stadium"],
                            ]
                        )

                    continue

                if count_end == 40:
                    break
                f_club, f_result, f_players, f_goals, f_changes = (
                    False,
                    False,
                    False,
                    False,
                    False,
                )
                try:
                    with open(
                        f"./raw/{competition}/{year}/CSVs/{str(game).zfill(3)}.csv", "r"
                    ) as f:
                        text = "".join(f.readlines())

                    date = catch_game_date(text)
                    if len(date) != 0:
                        date = date[0]
                    else:
                        date = ""

                    time = catch_game_time(text)
                    if len(time) != 0:
                        time = time[0]
                    else:
                        time = ""

                    stadium = catch_game_stadium(text)
                    if len(stadium) != 0:
                        stadium = stadium[0]
                    else:
                        stadium = ""

                    clubs = catch_teams(text)
                    assert len(clubs) == 1
                    f_club = True

                    result = final_result(text)
                    assert len(result) == 1
                    result = result[0]
                    f_result = True

                    players = catch_players(text)
                    assert len(players) >= 28
                    f_players = True

                    goals = catch_goals(text)
                    aux = result.upper().split("X")
                    assert len(goals) == int(aux[0].strip()) + int(aux[-1].strip())
                    f_goals = True

                    changes = find_changes(text)
                    # 5 regular + up to 2 concussion substitutions per team
                    assert len(changes) <= 14
                    f_changes = True

                    yellow_cards = catch_yellow_cards(text)
                    red_cards = catch_red_cards(text)

                    games[str(game).zfill(3)] = {
                        "Date": date,
                        "Time": time,
                        "Stadium": stadium,
                        "Home": clubs[0][0],
                        "Away": clubs[0][1],
                        "Result": result,
                        "Players": players,
                        "Goals": goals,
                        "Changes": changes,
                        "Yellow cards": yellow_cards,
                        "Red cards": red_cards,
                    }
                    adjustments = entry or dict()
                    for key, value in adjustments.items():
                        if key not in ("Added time", "Stoppages", "Note"):
                            games[str(game).zfill(3)][key] = value
                    games[str(game).zfill(3)] = add_match_time(
                        games[str(game).zfill(3)], catch_added_time(text), adjustments
                    )

                    count_end = 0
                    summary.append(
                        [
                            str(game).zfill(3),
                            clubs[0][0],
                            clubs[0][1],
                            date,
                            time,
                            stadium,
                        ]
                    )

                except FileNotFoundError:
                    count_end += 1
                except AssertionError:
                    cont_fail += 1
                    if not f_club:
                        errors.append(
                            f"Error during extracting clubs from game {game} of {year}'s {competition}."
                        )
                    elif not f_result:
                        errors.append(
                            f"Error during extracting result from game {game} of {year}'s {competition}."
                        )
                    elif not f_players:
                        errors.append(
                            f"Error during extracting players from game {game} of {year}'s {competition}."
                        )
                    elif not f_goals:
                        errors.append(
                            f"Error during extracting goals from game {game} of {year}'s {competition}."
                        )
                    elif not f_changes:
                        errors.append(
                            f"Error during extracting changes from game {game} of {year}'s {competition}."
                        )
                    else:
                        errors.append(
                            f"Error in game {game} of {year}'s {competition}."
                        )

            with open(f"./processed/{competition}_{year}_games.json", "w") as f:
                json.dump(games, f)
            if len(summary) == 1:
                continue
            with open(f"./raw/{competition}/{year}/summary.csv", "w") as f:
                writer = csv.writer(f)
                for row in summary:
                    writer.writerow(row)

    if len(errors) > 0:
        with open("./infos_errors_extract.csv", "w") as f:
            writer = csv.writer(f)
            for error in errors:
                writer.writerow([error])

    return cont_fail


def catch_squads(competitions, min_year, max_year, cleaning=True):
    """
    Updates the lineups data for each game in the specified competitions and years.

    Each game is split in subgames by its substitutions and red cards. Every
    subgame has the players on the field, the goals and yellow cards of each
    club (with the minute since the subgame's beginning) and its duration. The
    subgames' durations add up to the game's total time (see
    functions.match_time).

    Args:
        competitions (list): A list of competition names and codes in the format [(name, code)].
        min_year (int): The minimum year.
        max_year (int): The maximum year.
        cleaning (bool): Flag indicating whether to clear the console output before updating lineups. Defaults to True.
    """

    errors = list()
    for competition in competitions:
        competition = competition[0]
        for year in range(min_year, max_year + 1):
            year = str(year)
            if cleaning:
                clear()
            print(f'Beggining lineups update of {competition.replace("_", " ")} {year}')
            if not os.path.exists(f"./processed/{competition}_{year}_games.json"):
                continue
            # the squads come from the games, so they're updated with them
            if f"{competition}_{year}_squads.json" in os.listdir("processed/"):
                if os.path.getmtime(
                    f"./processed/{competition}_{year}_games.json"
                ) < os.path.getmtime(f"./processed/{competition}_{year}_squads.json"):
                    continue

            squads = {}
            with open(f"./processed/{competition}_{year}_games.json") as f:
                games = json.load(f)

            for game in games:
                if games[game] == {}:
                    continue

                home = games[game]["Home"]
                away = games[game]["Away"]
                players = games[game]["Players"]
                if players[0][1] == players[-1][1]:
                    continue

                if "Total time" in games[game]:
                    added_time = games[game]["Added time"]
                    total_time = games[game]["Total time"]
                else:
                    added_time, total_time = match_time(games[game], [0, 0])

                # the minutes without the stoppages (see functions.remove_stoppages)
                stoppages = games[game].get("Stoppages", [])
                game_players = treat_game_players(players, home, away)
                changes = [
                    (club, remove_stoppages(moment, stoppages), player_in, player_out)
                    for club, moment, player_in, player_out in treat_game_changes(
                        list(games[game]["Changes"]), home, away
                    )
                ]
                # each event apart, so a broken one doesn't drop the others
                events = {"Goals": [], "Red cards": [], "Yellow cards": []}
                for key in events:
                    for event in games[game][key]:
                        try:
                            events[key] += treat_game_events(
                                [event], home, away, players
                            )
                        except Exception as e:
                            errors.append(f"Treating {key.lower()}: {e}")
                for key in events:
                    events[key] = [
                        (remove_stoppages(moment, stoppages), player, club)
                        for moment, player, club in events[key]
                    ]
                goals = events["Goals"]
                red_cards = events["Red cards"]
                yellow_cards = events["Yellow cards"]

                # a red card is a substitution with no one coming in, unless it
                # is shown at the end of the game (or after it)
                breaks = changes + [
                    (club, moment, "", player)
                    for moment, player, club in red_cards
                    if time_position(moment, added_time) < total_time
                ]
                breaks = sorted(breaks, key=lambda x: time_position(x[1], added_time))
                positions = sorted(
                    set(max(0, time_position(b[1], added_time)) for b in breaks)
                )
                positions = [position for position in positions if position > 0]
                cuts = [0] + positions
                cuts.append(max(total_time, cuts[-1] + 1))

                squads[game] = {}
                squads[game]["Summary"] = {
                    "Home": home,
                    "Away": away,
                    "Result": games[game]["Result"],
                    "Date": games[game]["Date"],
                    "Time": games[game]["Time"],
                    "Stadium": games[game]["Stadium"],
                    "Added time": added_time,
                    "Total time": cuts[-1],
                }

                lineup = {"Home": [], "Away": []}
                for player in players:
                    if player == list():
                        continue
                    side = "Home" if player[1] == home else "Away"
                    if len(lineup[side]) == 11:
                        continue
                    lineup[side].append(re.findall("\d{6}", player[0])[0])

                def player_code(club, number):
                    try:
                        return game_players[club][number]
                    except KeyError:
                        errors.append(
                            f"Can't find player {number} of {club} in {game} of {year}'s {competition}"
                        )
                        return number

                def apply_break(club, player_in, player_out):
                    if club not in (home, away):
                        errors.append(
                            f"Can't find club {club} in {game} of {year}'s {competition}"
                        )
                        return
                    side = "Home" if club == home else "Away"
                    player_out = player_code(club, player_out)
                    if player_out not in lineup[side]:
                        # a substitute or a replaced player may be sent off
                        if player_in != "":
                            errors.append(
                                f"Can't change player {player_out} because he's already out of game {game} of {year}'s {competition}"
                            )
                        return
                    lineup[side].remove(player_out)
                    if player_in != "":
                        lineup[side].append(player_code(club, player_in))

                for club, moment, player_in, player_out in breaks:
                    if time_position(moment, added_time) <= 0:
                        apply_break(club, player_in, player_out)

                for i in range(len(cuts) - 1):
                    start, end = cuts[i], cuts[i + 1]
                    for club, moment, player_in, player_out in breaks:
                        if i > 0 and time_position(moment, added_time) == start:
                            apply_break(club, player_in, player_out)

                    subgame = {
                        "Home": {
                            "Squad": list(lineup["Home"]),
                            "Cards": [],
                            "Goals": [],
                        },
                        "Away": {
                            "Squad": list(lineup["Away"]),
                            "Cards": [],
                            "Goals": [],
                        },
                        "Time": end - start,
                    }
                    for kind, events in (("Goals", goals), ("Cards", yellow_cards)):
                        for moment, player, team in events:
                            position = time_position(moment, added_time)
                            if position > end or (position <= start and i > 0):
                                continue
                            if kind == "Goals" and player == "":
                                errors.append(
                                    f"Not found player whom score goal at {position}' on game between {home} and {away} in {year}'s {competition}"
                                )
                            elif team in (home, away):
                                try:
                                    player = game_players[team][player]
                                except KeyError:
                                    errors.append(
                                        f"Not found player {player} from {team} on game {game} of {year}'s {competition}"
                                    )

                            side = "Home" if team == home else "Away"
                            subgame[side][kind].append(
                                ((position - start, moment[2]), player)
                            )

                    squads[game][i] = subgame

            with open(f"./processed/{competition}_{year}_squads.json", "w") as f:
                json.dump(squads, f)

    if len(errors) > 0:
        with open("./infos_errors_catch.csv", "w") as f:
            writer = csv.writer(f)
            for error in errors:
                writer.writerow([error])
