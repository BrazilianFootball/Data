# Brazilian Soccer Data

[![DOI](https://zenodo.org/badge/646611229.svg)](https://doi.org/10.5281/zenodo.15207727)

In Brazil, soccer is a national passion. On 1959, was founded the first Brazillian Championship, named as "Taça Brasil". Since then, we had a lot of name and formats but, after 2001, we have a round-robin system. In 2001 and 2002, we have a playoff with the best 8 clubs of round robin and, in 2003, a full round-robin system was introducted. Furthermore, because the previously systems, between 2001 and 2005 the championship was changing the number os clubs in the competition. In 2006 the championship had 20 clubs, number that didn't change until now.

With technology, CBF (Confederação Brasileira de Futebol, or Brazilian Football Confederation), began to register the games in eletronic dockets, as could be see [here](https://conteudo.cbf.com.br/sumulas/2013/424172se.pdf). Thinking from a perspective of a data sciencist, would be very nice if we had this data avaliable for analysis and to construct models. Them, here we are.

This repository is organized in three main folders:
 - ```auxiliary```: with a `log` file and a `json` file with exceptions manually treated: whole games the parser can't read (with their players) or adjustments to the data read from a docket (e.g. its added time or stoppages)
 - ```results```: with all data we scraped
 - ```scripts```: with all code we use to scrape this data.

## Total games

|   Competition   |Total games|Scraped games|
|-----------------|-----------|-------------|
|Brazil Cup (2013)|    172    |     156     |
|Brazil Cup (2014)|    172    |     159     |
|Brazil Cup (2015)|    172    |     158     |
|Brazil Cup (2016)|    170    |     162     |
|Brazil Cup (2017)|    120    |     120     |
|Brazil Cup (2018)|    120    |     120     |
|Brazil Cup (2019)|    120    |     120     |
|Brazil Cup (2020)|    120    |     120     |
|Brazil Cup (2021)|    122    |     122     |
|Brazil Cup (2022)|    122    |     122     |
|Brazil Cup (2023)|    122    |     122     |
|Brazil Cup (2024)|    122    |     122     |
|Brazil Cup (2025)|    122    |     122     |
|Brazil Cup (2026)|    155    |     155     |
|  Serie A (2013) |    380    |     380     |
|  Serie A (2014) |    380    |     380     |
|  Serie A (2015) |    380    |     380     |
|  Serie A (2016) |    380    |     379     |
|  Serie A (2017) |    380    |     380     |
|  Serie A (2018) |    380    |     380     |
|  Serie A (2019) |    380    |     380     |
|  Serie A (2020) |    380    |     380     |
|  Serie A (2021) |    380    |     380     |
|  Serie A (2022) |    380    |     380     |
|  Serie A (2023) |    380    |     380     |
|  Serie A (2024) |    380    |     380     |
|  Serie A (2025) |    380    |     380     |
|  Serie A (2026) |    380    |     380     |
|  Serie B (2013) |    380    |     380     |
|  Serie B (2014) |    380    |     379     |
|  Serie B (2015) |    380    |     380     |
|  Serie B (2016) |    380    |     380     |
|  Serie B (2017) |    380    |     380     |
|  Serie B (2018) |    380    |     380     |
|  Serie B (2019) |    380    |     379     |
|  Serie B (2020) |    380    |     379     |
|  Serie B (2021) |    380    |     380     |
|  Serie B (2022) |    380    |     380     |
|  Serie B (2023) |    380    |     380     |
|  Serie B (2024) |    380    |     380     |
|  Serie B (2025) |    380    |     380     |
|  Serie B (2026) |    384    |     384     |
|  Serie C (2013) |    220    |     213     |
|  Serie C (2014) |    194    |     194     |
|  Serie C (2015) |    194    |     194     |
|  Serie C (2016) |    194    |     194     |
|  Serie C (2017) |    194    |     193     |
|  Serie C (2018) |    194    |     194     |
|  Serie C (2019) |    194    |     194     |
|  Serie C (2020) |    206    |     206     |
|  Serie C (2021) |    206    |     206     |
|  Serie C (2022) |    216    |     216     |
|  Serie C (2023) |    216    |     216     |
|  Serie C (2024) |    216    |     216     |
|  Serie C (2025) |    216    |     216     |
|  Serie C (2026) |    216    |     216     |
|  Serie D (2013) |    190    |     190     |
|  Serie D (2014) |    200    |     195     |
|  Serie D (2015) |    190    |     190     |
|  Serie D (2016) |    266    |     266     |
|  Serie D (2017) |    266    |     266     |
|  Serie D (2018) |    266    |     266     |
|  Serie D (2019) |    266    |     266     |
|  Serie D (2020) |    518    |     516     |
|  Serie D (2021) |    518    |     518     |
|  Serie D (2022) |    510    |     510     |
|  Serie D (2023) |    510    |     510     |
|  Serie D (2024) |    510    |     510     |
|  Serie D (2025) |    510    |     509     |
|  Serie D (2026) |    610    |     610     |

Follow these steps to configure the pre-commit hook via command line:

1. Clone the repository and navigate to the directory:

   ```bash
   git clone <repository-url> && cd <repository-directory>
   ```

2. Run the setup script:

    ```
    cp _locally/scripts/pre-commit.sh .git/hooks/pre-commit && chmod +x .git/hooks/pre-commit
    ```

This script copies the pre-commit script to .git/hooks/ and sets execution permissions.

3. The pre-commit hook is now configured in your local repository.

After setup, the pre-commit hook will run automatically before each commit. If any issues are found, the commit process will halt, allowing you to fix them before proceeding.

If you encounter any issues or have questions, please refer to the documentation or contact the repository maintainers for assistance.

## Know problems

### Won't fix:
 - Some dockets are incomplete (e.g. the Serie D 2025 docket of game 021 lists only 4 players and its goals have no shirt numbers). Despite saving the docket and the problem on a info log, we won't fix that information.
