import nltk
import pandas as pd

# NLTK Dutch stopwords, vendored so import never hits nltk.org (503/429).
DUTCH_STOPWORDS = frozenset(
    {
        "aan",
        "al",
        "alles",
        "als",
        "altijd",
        "andere",
        "ben",
        "bij",
        "daar",
        "dan",
        "dat",
        "de",
        "der",
        "deze",
        "die",
        "dit",
        "doch",
        "doen",
        "door",
        "dus",
        "een",
        "eens",
        "en",
        "er",
        "ge",
        "geen",
        "geweest",
        "haar",
        "had",
        "heb",
        "hebben",
        "heeft",
        "hem",
        "het",
        "hier",
        "hij",
        "hoe",
        "hun",
        "iemand",
        "iets",
        "ik",
        "in",
        "is",
        "ja",
        "je",
        "kan",
        "kon",
        "kunnen",
        "maar",
        "me",
        "meer",
        "men",
        "met",
        "mij",
        "mijn",
        "moet",
        "na",
        "naar",
        "niet",
        "niets",
        "nog",
        "nu",
        "of",
        "om",
        "omdat",
        "onder",
        "ons",
        "ook",
        "op",
        "over",
        "reeds",
        "te",
        "tegen",
        "toch",
        "toen",
        "tot",
        "u",
        "uit",
        "uw",
        "van",
        "veel",
        "voor",
        "want",
        "waren",
        "was",
        "wat",
        "werd",
        "wezen",
        "wie",
        "wil",
        "worden",
        "wordt",
        "zal",
        "ze",
        "zelf",
        "zich",
        "zij",
        "zijn",
        "zo",
        "zonder",
        "zou",
    }
)

stemmer = nltk.stem.SnowballStemmer("dutch")
stopwords = DUTCH_STOPWORDS


class Preprocessor:
    @classmethod
    def preprocessing(cls, txt: str) -> str:
        stemmed = stemmer.stem(txt).split()  # ty:ignore[invalid-argument-type, missing-argument]
        filtered_words = [word for word in stemmed if word not in stopwords]
        return " ".join(filtered_words)

    @classmethod
    def combine_df(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Generate new vectorised column 'embedding' in the dataframe"""
        columns = df.columns
        df["combined_col"] = ""
        for col in columns:
            df["combined_col"] += " - " + df[col]
        return df["combined_col"].str[3:]  # cut off the first ' - '
