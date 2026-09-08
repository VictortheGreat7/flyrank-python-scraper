import requests


def main():
    try:
        welcome_note = requests.get("https://books.toscrape.com/robots.txt")
        welcome_note.raise_for_status()
        return welcome_note.text
    except requests.RequestException:
        print("no robots file found")


if __name__ == "__main__":
    main()
