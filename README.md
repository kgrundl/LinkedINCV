A "LinkedIn Profile" adapter.

# Usage

- Open your LinkedIn Profile and export via Ressources.
- Put the "Profile.pdf" into the correct subfolder for your language (default: "en" - see main.py)
- Run the main-script with the correct parameters

# Usecase

I had the challenge, that I wanted to have minimal sources of truth for my CV data.
So I decided to put everything on the biggest platform (LinkedIn) and use it as base.
There are two exports: via csv or via PDF.

- csv takes a long time and kills all formatting export
- PDF is (imho) not nicely formatted

So I decided to
a. craft manually a one-pager as nice overview for the human to read
b. reformat the pdf-export from LinkedIn as a detailed of attachment for the CV for humans and AIs.
These scripts adress "b".
