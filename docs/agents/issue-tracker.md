# Issues : GitHub

Les issues du projet vivent dans GitHub Issues. Utilise la CLI `gh` pour tout. Le dépôt se déduit de `git remote -v`.

## Commandes

- Créer : `gh issue create --title "..." --body "..."` (heredoc pour un corps multi-lignes)
- Lire : `gh issue view <n> --json number,title,body,labels,comments`
- Lister : `gh issue list --state open --json number,title,labels` (+ `--label`)
- Commenter : `gh issue comment <n> --body "..."`
- Label : `gh issue edit <n> --add-label "..."` / `--remove-label "..."`
- Fermer : `gh issue close <n> --comment "..."`
- Sous-issue : `gh issue edit <parent> --add-sub-issue <enfant>`, ou `Part of #<parent>` en tête du corps de l'enfant

Les PR ne servent pas de demandes à trier (**PRs as a request surface: no**).

Quand un skill dit « publie dans le tracker » : crée une issue. « Récupère le ticket » : lis-la comme ci-dessus.

## Comment écrire une issue ou un doc

Écris comme un dev flemmard et malin : le minimum de mots, mais tout ce qu'il faut. Source : la liste « Signs of AI writing » de Wikipédia.

- **Titre** : ce qui casse ou ce qu'on veut, moins de 10 mots. Pas de majuscule à chaque mot.
- **Corps** : quoi, pourquoi en une ligne, puis les étapes ou la commande. Pour un bug : ce qui arrive, ce qui devrait arriver, comment le reproduire.
- **Phrases courtes**, mots simples, « est » plutôt que « fait office de ».
- **Pas de** : mots gonflés (crucial, robuste, incontournable, tournant), « pas seulement X mais Y », listes de trois forcées, gras dans les phrases, tirets longs en série, émojis, phrase de conclusion qui répète, ton service client (« n'hésitez pas », « voici »), précautions inutiles.
- **Rien d'inventé** : pas de chiffre, de lien ou de nom de fichier non vérifié. Si tu ne sais pas, écris « à vérifier ».
- Un fait, une fois. On relit à voix haute : si ça sonne « communiqué de presse », on coupe.
