from itou.insertion.models import ServiceView
from itou.metabase.tables.mobilization_events import get_user_kind
from itou.metabase.tables.utils import MetabaseTable, get_column_from_field, get_model_field


TABLE = MetabaseTable(name="services_views_v0")
TABLE.add_columns(
    [
        get_column_from_field(get_model_field(ServiceView, "pk"), "id"),
        get_column_from_field(get_model_field(ServiceView, "created_at"), name="date"),
        get_column_from_field(get_model_field(ServiceView, "visit_id"), name="visit_id"),
        {"name": "user_kind", "type": "varchar", "comment": "Type d’utilisateur", "fn": get_user_kind},
        get_column_from_field(get_model_field(ServiceView, "user"), name="user_id"),
        get_column_from_field(
            get_model_field(ServiceView, "prescriber_organization"), name="user_prescriber_organization_id"
        ),
        get_column_from_field(get_model_field(ServiceView, "company"), name="user_company_id"),
        get_column_from_field(get_model_field(ServiceView, "service_uid"), name="service_uid"),
        get_column_from_field(get_model_field(ServiceView, "search"), name="search_id"),
        {
            "name": "search_rank",
            "type": "integer",
            "comment": "Rang du service dans les résultats de la recherche d’origine",
            "fn": lambda o: o.search_rank,
        },
        get_column_from_field(get_model_field(ServiceView, "origin"), name="origin"),
        get_column_from_field(get_model_field(ServiceView, "referer_host"), name="referer_host"),
    ]
)
