# Politique de sécurité

Le Grimoire du Cœur est un projet de fans, **bénévole et non lucratif**. On n'a pas d'équipe sécurité,
mais on prend au sérieux tout ce qui pourrait mettre en danger les personnes qui utilisent nos outils,
nos sites ou nos patchs.

Cette page s'applique à **tous les dépôts de l'organisation [Grimoire-du-Coeur](https://github.com/Grimoire-du-Coeur)**
qui n'ont pas leur propre `SECURITY.md`.

## Signaler un problème de sécurité, en privé

**N'ouvrez pas d'issue publique** et n'en parlez pas dans un salon public : tout le monde pourrait lire
les détails avant qu'on ait corrigé.

Passez par le signalement privé de GitHub :

1. Ouvrez le dépôt concerné.
2. Allez dans l'onglet **Security** (Sécurité).
3. Cliquez sur **Report a vulnerability** (Signaler une vulnérabilité).
4. Décrivez le problème et envoyez. Seuls les mainteneurs du dépôt verront votre message.

Adresse directe : `https://github.com/Grimoire-du-Coeur/<dépôt>/security/advisories/new`

Si le bouton n'apparaît pas sur un dépôt, contactez un membre de l'équipe **en message privé** sur
[notre Discord](https://discord.gg/personafr), sans publier les détails dans un salon.

### Ce qui nous aide

- le dépôt et le fichier (ou la page, la commande) concernés ;
- les étapes pour reproduire le problème ;
- ce qu'un attaquant pourrait en faire ;
- une idée de correctif, si vous en avez une.

### Ce qui se passe ensuite

On est bénévoles : on répond dès qu'on peut, en général en quelques jours. On vous tient au courant
de l'avancement dans le signalement, on corrige, puis on vous crédite si vous le souhaitez.
Merci de nous laisser le temps de corriger avant d'en parler publiquement.

## Ce qui est concerné

- nos outils (patcher web, outils de relecture, scripts d'extraction et d'injection) ;
- nos sites et nos jeux en ligne ;
- nos workflows GitHub Actions et tout secret qui se serait retrouvé dans un dépôt.

Seule la dernière version de chaque projet (la branche par défaut et la dernière publication) est corrigée.

Une faute de traduction, un bug d'affichage ou un plantage sans conséquence sur la sécurité ne sont pas
des failles : pour ça, une issue classique sur le dépôt concerné est parfaite.

## Aucune ROM, aucune donnée de jeu

**On ne distribue jamais de ROM, d'ISO ni de données de jeu**, ni dans nos dépôts, ni dans nos
publications, ni sur demande. Nos patchs ne contiennent que nos modifications et s'appliquent sur une
copie du jeu que vous possédez déjà légalement.

Si vous tombez sur un fichier de jeu, une ROM ou un secret (jeton, mot de passe) publié par erreur dans
l'un de nos dépôts, signalez-le de la même façon, en privé : on le retirera au plus vite.

Persona, Shin Megami Tensei et l'ensemble des œuvres citées sont la propriété d'ATLUS et de SEGA.
