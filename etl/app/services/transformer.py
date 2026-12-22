import pandas as pd
from typing import Literal, TypedDict
import app.config.config as configuration


class SiteData(TypedDict):
    algoritme_versions: list[dict]
    organisation_details: list[dict]


class Transformer:
    def __init__(self, json: SiteData):
        self.algoritme_versions = json["algoritme_versions"]
        self.organisation_details = json["organisation_details"]

        self.df_organisation_columns = configuration.df_organisation_columns
        self.df_organisation_details_columns = (
            configuration.df_organisation_details_columns
        )
        self.df_algoritme_columns = configuration.df_algoritme_columns
        self.df_algoritme_version_columns = configuration.df_algoritme_version_columns

    def json_to_df(
        self,
        table_name: Literal[
            "algoritme",
            "algoritme_version",
            "organisation",
            "organisation_details",
            "action_history",
        ],
    ):
        match table_name:
            case "organisation_details":
                return self.get_organisation_details_df()
            case "organisation":
                return self.get_organisation_df()
            case "algoritme":
                return self.get_algoritme_df()
            case "algoritme_version":
                return self.get_algoritme_version_df()
            case "action_history":
                return self.df_action_history

    def get_organisation_df(self) -> pd.DataFrame:
        # reindex: exports from before `type`/`parent_id` were added still load.
        df = pd.DataFrame(self.organisation_details).reindex(
            columns=self.df_organisation_columns
        )
        df = df.astype(object).where(df.notna(), None)

        # only want unique organisations
        df.drop_duplicates(subset="org_id", keep="first", inplace=True)
        df = df.reset_index(drop=True).reset_index()
        df.rename(
            columns={"index": "id"},
            inplace=True,
        )

        self.df_organisation = self._add_hierarchy_stats(df)
        return self.df_organisation

    def _add_hierarchy_stats(self, df: pd.DataFrame) -> pd.DataFrame:
        """The pre-computed columns the organisation filter reads. Same rules as
        OrganisationRepository.recalculate_hierarchy_stats in the backend,
        computed here because the ETL writes the tables directly.
        """
        own_count: dict[str, int] = {}
        for version in self.algoritme_versions:
            if version.get("language") == "NLD":
                owner = version.get("owner")
                own_count[owner] = own_count.get(owner, 0) + 1

        parent_of = dict(zip(df["org_id"], df["parent_id"]))

        descendant_count: dict[str, int] = {}
        for org_id, count in own_count.items():
            parent_id, visited = parent_of.get(org_id), set()
            while parent_id and parent_id not in visited:
                visited.add(parent_id)
                descendant_count[parent_id] = descendant_count.get(parent_id, 0) + count
                parent_id = parent_of.get(parent_id)

        has_published_descendants = set(descendant_count)
        navigable = {
            row.org_id
            for row in df.itertuples()
            if own_count.get(row.org_id, 0) > 0
            or bool(row.show_page)
            or row.org_id in has_published_descendants
        }
        has_navigable_children = {
            row.parent_id for row in df.itertuples() if row.org_id in navigable and row.parent_id
        }

        df["has_published_descendants"] = df["org_id"].isin(has_published_descendants)
        df["descendant_algorithm_count"] = df["org_id"].map(descendant_count).fillna(0).astype(int)
        df["has_navigable_children"] = df["org_id"].isin(has_navigable_children)
        return df

    def _drop_organisation_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        return df.drop(columns=[c for c in self.df_organisation.columns if c != "id"])

    def get_organisation_details_df(self) -> pd.DataFrame:
        df = pd.DataFrame(self.organisation_details)[
            [*self.df_organisation_details_columns, "org_id"]
        ].copy()

        # The column rename allows merging.
        merged_df = pd.merge(self.df_organisation, df, on="org_id", how="inner")

        # Clean-up merge
        merged_df = self._drop_organisation_columns(merged_df)
        merged_df.rename(columns={"id": "organisation_id"}, inplace=True)

        # Have an explicit id column, because it is a foreign key. So you need to be able to merge with it.
        merged_df.reset_index(inplace=True)
        merged_df.rename(columns={"index": "id"}, inplace=True)
        self.df_organisation_details = merged_df
        return self.df_organisation_details

    def get_algoritme_df(self) -> pd.DataFrame:
        # Should be based on df_organisation... is not yet
        df = pd.DataFrame(self.algoritme_versions)[
            [*self.df_algoritme_columns, "owner"]
        ].copy()

        # Duplicates arising from multi-language records.
        df.drop_duplicates(subset="lars", keep="first", inplace=True)

        # The column rename allows merging.
        df.rename(columns={"owner": "org_id"}, inplace=True)
        merged_df = pd.merge(self.df_organisation, df, on="org_id", how="inner")

        # Clean-up merge
        merged_df.rename(columns={"id": "organisation_id"}, inplace=True)
        merged_df = self._drop_organisation_columns(merged_df)

        # Have an explicit id column, because it is a foreign key. So you need to be able to merge with it.
        merged_df.reset_index(inplace=True)
        merged_df.rename(columns={"index": "id"}, inplace=True)
        self.df_algoritme = merged_df
        return self.df_algoritme

    def get_algoritme_version_df(self) -> pd.DataFrame:
        df = pd.DataFrame(self.algoritme_versions)
        if "first_publication_dt" not in df.columns:
            df["first_publication_dt"] = None

        #  Column 'lars' is needed to match foreign keys.
        df = df[[*self.df_algoritme_version_columns, "lars", "first_publication_dt"]].copy()

        # Add id from the df_algoritme to this df as foreign key.
        merged_df = pd.merge(self.df_algoritme, df, on="lars", how="inner")
        merged_df.rename(
            columns={"id": "algoritme_id", "create_dt_x": "create_dt"}, inplace=True
        )
        merged_df.drop(["lars", "create_dt_y", "organisation_id"], axis=1, inplace=True)
        merged_df["state"] = "PUBLISHED"

        # An explicit id, so the publication events below can refer to each version.
        merged_df.reset_index(drop=True, inplace=True)
        merged_df.insert(0, "id", merged_df.index)

        self.df_action_history = self._publication_events(merged_df)
        return merged_df.drop(columns=["first_publication_dt"])

    @staticmethod
    def _publication_events(versions: pd.DataFrame) -> pd.DataFrame:
        """One "published" event per version, dated at the algorithm's first
        publication, so the dashboard's trend charts have a history to count.

        Anonymous by construction: the export carries no user, so every event is
        attributed to the placeholder "import". Exports from before the date was
        added fall back to the algorithm's creation date.
        """
        published_at = versions["first_publication_dt"].where(
            versions["first_publication_dt"].notna(), versions["create_dt"]
        )
        return pd.DataFrame(
            {
                "id": range(len(versions)),
                "algoritme_version_id": versions["id"],
                "operation": "published",
                "user_id": "import",
                "create_dt": pd.to_datetime(published_at, utc=True, format="ISO8601"),
            }
        )
