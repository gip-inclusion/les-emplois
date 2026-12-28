from itou.insertion.models import ServiceSearch
from itou.metabase.tables.mobilization_events import get_user_kind
from itou.metabase.tables.utils import MetabaseTable, get_column_from_field, get_model_field


TABLE = MetabaseTable(name="services_searches_v0")
TABLE.add_columns(
    [
        get_column_from_field(get_model_field(ServiceSearch, "pk"), "id"),
        get_column_from_field(get_model_field(ServiceSearch, "created_at"), name="date"),
        get_column_from_field(get_model_field(ServiceSearch, "visit_id"), name="visit_id"),
        {"name": "user_kind", "type": "varchar", "comment": "Type d’utilisateur", "fn": get_user_kind},
        get_column_from_field(get_model_field(ServiceSearch, "user"), name="user_id"),
        get_column_from_field(
            get_model_field(ServiceSearch, "prescriber_organization"), name="user_prescriber_organization_id"
        ),
        get_column_from_field(get_model_field(ServiceSearch, "company"), name="user_company_id"),
        get_column_from_field(
            get_model_field(ServiceSearch, "job_seeker"),
            name="beneficiary_id",
            comment="ID C1 de l’usager pour lequel la recherche est faite",
        ),
        get_column_from_field(get_model_field(ServiceSearch, "loc_kind"), name="loc_kind"),
        get_column_from_field(get_model_field(ServiceSearch, "loc_code"), name="loc_code"),
        get_column_from_field(get_model_field(ServiceSearch, "keyword"), name="keyword"),
        get_column_from_field(get_model_field(ServiceSearch, "categories"), name="categories", field_type="varchar[]"),
        get_column_from_field(get_model_field(ServiceSearch, "thematics"), name="thematics", field_type="varchar[]"),
        get_column_from_field(get_model_field(ServiceSearch, "reception"), name="reception"),
        get_column_from_field(get_model_field(ServiceSearch, "services"), name="services", field_type="varchar[]"),
        get_column_from_field(
            get_model_field(ServiceSearch, "funding_labels"), name="funding_labels", field_type="varchar[]"
        ),
        get_column_from_field(get_model_field(ServiceSearch, "page"), name="page"),
        get_column_from_field(get_model_field(ServiceSearch, "num_results"), name="num_results"),
        get_column_from_field(
            get_model_field(ServiceSearch, "result_uids"), name="result_uids", field_type="varchar[]"
        ),
        get_column_from_field(get_model_field(ServiceSearch, "no_suggestion"), name="no_suggestion"),
        get_column_from_field(get_model_field(ServiceSearch, "distance"), name="distance"),
        get_column_from_field(get_model_field(ServiceSearch, "publics"), name="publics", field_type="varchar[]"),
        get_column_from_field(get_model_field(ServiceSearch, "fees"), name="fees", field_type="varchar[]"),
        get_column_from_field(get_model_field(ServiceSearch, "sources"), name="sources", field_type="varchar[]"),
    ]
)
