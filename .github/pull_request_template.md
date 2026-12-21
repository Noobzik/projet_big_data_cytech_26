# Pull Request — Assignment Submission


## Group Members
List every member who contributed to this submission (full name + student ID, if used).

| # | Full name | Class      |
|---|-----------|------------|
| 1 | Tom Conti |     A      |

## Description
Briefly describe what this PR implements or fixes.

- Cette PR implémente le projet de Data Engineering visant à étudier une architecture de type CAC 40 dans l'objectif d'entrainer un modèle d'IA à prédire ces données.

## Checklist
- [X] Code compiles / runs without errors
- [X] Code follows the formatting guidelines
- [X] Unit tests added or updated (if applicable)
- [X] All tests pass locally
- [X] Documentation / comments updated where needed
- [X] No unused files, debug prints, or commented-out code left in
- [X] Report is available at class Microsoft Teams assignement tab

## How to Test
Steps the grader should follow to run/verify this submission for each exercice.

1. exercice 1: dans le fichier de l'exercice
    - '''bash sbt test '''
    - '''bash sbt run '''
2. exercice 2: dans le fichier de l'exercice
    - '''bash sbt test '''
    - '''bash sbt run '''
3. exercice 4: à la racine du projet
    - '''bash uv run pytest exo4_dashboard/tests -v '''
    - '''bash uv run streamlit run exo4_dashboard/app.py '''

## Known Issues / Limitations
List anything that doesn't work yet or was intentionally left out of scope.

- Le script de l'exercice 2 a tendance à avoir un problème d'utilisation de la mémoire RAM, j'ai essayé de réduire ce problème dans le code et ajouter -Xmx2g à l'option de ma VM m'a permis de tout de même run le script.


## Additional Comments
Anything else the grader should know (e.g., extensions granted, late submission reason, environment quirks).

- L'exercice 5 n'a pas été réalisé mais certaine piste d'implémentation ont été réfléchis en conclusion du rapport. 
