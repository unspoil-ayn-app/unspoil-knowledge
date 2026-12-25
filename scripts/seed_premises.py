#!/usr/bin/env python3
"""Writes the hand-written starter premises into premises/ (and, when given a second folder, into the app's assets). Premises written here are never replaced by the job.
Usage: python3 scripts/seed_premises.py [extra_output_folder]"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_premises as bp

SEED = [
 # (title, kind, year, premise)
 ("Spider-Man: Brand New Day", "movie", "2026", "Peter Parker, now a more experienced Spider-Man, tries to protect New York as a new danger forces him to face the cost of his double life."),
 ("Supergirl", "movie", "2026", "Kara Zor-El, hardened by a life far from home, joins a young girl on a dangerous journey across the galaxy to bring a killer to justice."),
 ("Toy Story 5", "movie", "2026", "Woody, Buzz and the gang discover that a glowing tablet is competing for their kid's attention, and the toys must fight to stay part of her world."),
 ("The Mandalorian & Grogu", "movie", "2026", "Din Djarin and Grogu are sent on a mission for the New Republic while the remnants of the Empire still threaten the galaxy."),
 ("Dune: Part Three", "movie", "2026", "Years after taking the throne, Paul Atreides faces a conspiracy at the heart of the empire he conquered."),
 ("Avatar: Fire and Ash", "movie", "2025", "Jake Sully and his family face a new and hostile Na'vi clan as the fight for Pandora grows more dangerous."),
 ("Zootopia 2", "movie", "2025", "Judy Hopps and Nick Wilde are pulled into a new case when a mysterious reptile arrives in the city of Zootopia."),
 ("The Odyssey", "movie", "2026", "After the fall of Troy, the cunning hero Odysseus spends years of perilous trials trying to return home to his family."),
 ("Project Hail Mary", "movie", "2026", "A teacher turned astronaut wakes alone on a spacecraft with no memory and must work out how to save the Earth from a threat to the sun."),
 ("Michael", "movie", "2026", "The life and the music of Michael Jackson, from his first steps on stage with his brothers to a solo career that changed pop for ever."),
 ("A Minecraft Movie", "movie", "2025", "Four misfits are pulled into the cube-shaped Overworld and must learn to craft, build and fight to find their way home."),
 ("Superman", "movie", "2025", "Torn between his alien heritage and his human upbringing, Superman must protect Metropolis from the schemes of Lex Luthor."),
 ("The Fantastic Four: First Steps", "movie", "2025", "Marvel's first family, living in a retro-futuristic 1960s world, must protect Earth from the planet-devouring Galactus."),
 ("Thunderbolts*", "movie", "2025", "A band of misfit antiheroes is sent on a dangerous mission by the government and must learn to work together to survive it."),
 ("Mission: Impossible - The Final Reckoning", "movie", "2025", "Ethan Hunt races to stop a rogue artificial intelligence that is taking control of the world's most dangerous weapons."),
 ("Jurassic World Rebirth", "movie", "2025", "A team travels to a forbidden island to collect DNA from the three largest prehistoric creatures for a life-saving medical breakthrough."),
 ("Sinners", "movie", "2025", "Twin brothers return to their Mississippi hometown to open a juke joint, only to find that an ancient evil has followed them there."),
 ("Weapons", "movie", "2025", "When all but one child of a class vanish on the same night, a small town searches for answers and someone to blame."),
 ("KPop Demon Hunters", "movie", "2025", "A famous K-pop girl group secretly protects its fans from demons with the power of their songs, until a rival boy band of demons arrives."),
 ("F1", "movie", "2025", "A veteran driver returns to Formula 1 to lead a struggling team and mentor an ambitious rookie."),
 ("Mortal Kombat II", "movie", "2026", "The champions of Earthrealm are forced into a new and deadly tournament against the warriors of Outworld."),
 ("Stranger Things", "series", "2016", "In 1980s Hawkins, a group of friends faces supernatural forces and secret experiments leaking from a dark dimension called the Upside Down."),
 ("The Last of Us", "series", "2023", "Twenty years after a fungal pandemic destroyed civilization, a hardened survivor must escort a teenage girl across a ruined America."),
 ("Wednesday", "series", "2022", "Wednesday Addams, sent to a school for outcasts, investigates a string of murders while learning to live among her classmates."),
 ("House of the Dragon", "series", "2022", "Generations before the Game of Thrones, a rivalry inside House Targaryen tears the Seven Kingdoms apart."),
 ("The Boys", "series", "2019", "A group of vigilantes sets out to take down corrupt superheroes who abuse their powers and answer to no one."),
 ("Severance", "series", "2022", "Employees whose work and personal memories have been surgically separated begin to question what their company is really doing."),
 ("Squid Game", "series", "2021", "Hundreds of players deep in debt accept a mysterious invitation to compete in children's games for a life-changing prize, with deadly stakes."),
 ("The Bear", "series", "2022", "A young fine-dining chef returns to Chicago to run his late brother's chaotic sandwich shop and the family that comes with it."),
 ("Andor", "series", "2022", "In the dark years of the Empire, a thief named Cassian Andor is drawn into the first sparks of a rebellion."),
 ("Fallout", "series", "2024", "Two centuries after nuclear war, a young woman leaves her safe underground vault and steps into the wasteland above."),
 ("Silo", "series", "2023", "Thousands of people live in a giant underground silo, where asking what lies outside is forbidden."),
 ("Daredevil: Born Again", "series", "2025", "Matt Murdock, a blind lawyer with extraordinary senses, is drawn back into a fight against crime boss Wilson Fisk, who now has big plans for New York."),
 ("Dune: Prophecy", "series", "2024", "Two sisters of the Harkonnen family fight to protect the future of humanity and found the order that becomes the Bene Gesserit."),
 ("The Witcher", "series", "2019", "Geralt of Rivia, a monster hunter for hire, finds his fate bound to a princess and a sorceress in a world that distrusts them all."),
 ("The Pitt", "series", "2025", "The doctors and nurses of a Pittsburgh emergency department face one brutal fifteen-hour shift, hour by hour."),
 ("Adolescence", "series", "2025", "When a thirteen-year-old boy is arrested for the murder of a classmate, his family and community struggle to understand how it could happen."),
 ("Alien: Earth", "series", "2025", "In the year 2120, a mysterious spaceship crashes on Earth and brings a deadly new threat with it."),
 ("A Knight of the Seven Kingdoms", "series", "2026", "A young, honest knight and his small squire wander Westeros a century before the Game of Thrones."),
 ("One Piece", "series", "2023", "Monkey D. Luffy and his crew sail the Grand Line in search of the greatest treasure in the world."),
 ("Rick and Morty", "series", "2013", "A reckless mad scientist drags his anxious grandson through dangerous adventures across dimensions."),
 ("Invincible", "series", "2021", "Mark Grayson, the teenage son of the world's greatest superhero, begins to develop powers of his own and finds out what that heritage costs."),
 ("Arcane", "series", "2021", "Two sisters grow up on opposite sides of a conflict between the wealthy city of Piltover and the undercity of Zaun."),
 ("Harry Potter", "series", "2027", "A boy who has lived with an unloving family learns on his eleventh birthday that he is a wizard and starts school at Hogwarts."),
 ("Grand Theft Auto VI", "game", "2026", "An open-world crime game set in the state of Leonida, a sun-soaked Vice City and its surroundings, following two lead characters in a story of heists and trouble."),
 ("Hollow Knight: Silksong", "game", "2025", "Hornet, protector of a fallen kingdom, is taken to the land of Pharloom and must climb to its citadel through deadly lands full of strange insects."),
 ("Ghost of Yotei", "game", "2025", "Atsu, a lone mercenary haunted by the killers of her family, hunts them across the wilderness of Hokkaido in the 1600s."),
 ("Ghost of Yōtei", "game", "2025", "Atsu, a lone mercenary haunted by the killers of her family, hunts them across the wilderness of Hokkaido in the 1600s."),
 ("Death Stranding 2: On the Beach", "game", "2025", "Sam Bridges and his crew set out to reconnect a shattered world and save humanity from extinction."),
 ("Kingdom Come: Deliverance II", "game", "2025", "Henry, a blacksmith's son turned warrior, fights to survive in a medieval Bohemia torn apart by war."),
 ("Clair Obscur: Expedition 33", "game", "2025", "Every year the Paintress wakes and paints a number, and everyone of that age fades away; a band of expeditioners sets out to stop her."),
 ("Hades II", "game", "2025", "Melinoë, princess of the Underworld, fights her way out of the depths to challenge the Titan of Time."),
 ("007 First Light", "game", "2026", "A young James Bond earns his licence to kill in a story of the first missions that shape the spy he becomes."),
 ("Cyberpunk 2077", "game", "2020", "V, a mercenary in Night City, hunts for a one-of-a-kind implant that holds the key to immortality."),
 ("Elden Ring", "game", "2022", "A Tarnished warrior returns to the Lands Between to claim the Elden Ring and become the Elden Lord."),
 ("Baldur's Gate 3", "game", "2023", "A mind flayer parasite in your head sets you on a quest across the Forgotten Realms to find a cure before it changes you."),
 ("Borderlands 4", "game", "2025", "New Vault Hunters land on the unexplored planet Kairos to bring down a tyrant who keeps its people in chains."),
 ("Jujutsu Kaisen", "anime", "2020", "A high school student swallows a cursed object and joins a school of sorcerers who fight deadly curses in secret."),
 ("Demon Slayer: Kimetsu no Yaiba", "anime", "2019", "After his family is slaughtered by demons and his sister turned into one, Tanjiro sets out to become a demon slayer and cure her."),
 ("Frieren: Beyond Journey's End", "anime", "2023", "Long after her party of heroes defeated the Demon King, an elf mage sets out to understand the humans she once travelled with."),
 ("Solo Leveling", "anime", "2024", "The weakest hunter in the world gains a mysterious power that lets him level up without limit."),
 ("Chainsaw Man", "anime", "2022", "Denji, a poor teenager who hunts devils to pay off a debt, merges with his devil pet and becomes the Chainsaw Man."),
 ("Spy x Family", "anime", "2022", "A spy, an assassin and a telepath pose as a normal family to protect world peace, each keeping their secret from the others."),
 ("Dandadan", "anime", "2024", "A girl who believes in ghosts and a boy who believes in aliens each prove the other right when they run into the supernatural."),
 ("Kaiju No. 8", "anime", "2024", "A thirty-two-year-old cleaner gains the power to turn into a kaiju and must hide it while joining the force that hunts them."),
 ("Dr. Stone", "anime", "2019", "Thousands of years after all of humanity is turned to stone, a gifted young scientist sets out to rebuild civilization with science."),
]


def main():
    outs = [bp.PREM] + sys.argv[1:]
    bank = {}
    bad = 0
    for title, kind, year, premise in SEED:
        if not bp.valid(premise, title):
            print("REJECTED by the rules:", title, "|", premise); bad += 1; continue
        for j, k in enumerate(bp.keys_for(title, year)):
            if j == 0 or k not in bank:
                bank[k] = {"p": premise, "t": title, "y": year, "k": kind, "d": "2026-12-23", "s": "seed"}
    by = {}
    for k, v in bank.items():
        by.setdefault(bp.shard(k), {})[k] = v
    for out in outs:
        os.makedirs(out, exist_ok=True)
        for s, d in by.items():
            path = os.path.join(out, s + ".json")
            old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
            old.update({k: v for k, v in d.items() if k not in old})          # never replace what is already there
            json.dump(dict(sorted(old.items())), open(path, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(len(SEED) - bad, "seed premises,", len(bank), "keys,", len(by), "shards;", bad, "rejected")


if __name__ == "__main__":
    main()
