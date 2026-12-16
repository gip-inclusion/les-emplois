from huey.contrib.djhuey import on_commit_task

from itou.external_data.apis.ft_connect import import_user_ft_data
from itou.utils import triggers


# The arguments are keyword-only so that Sentry sees them as task *kwargs*: task args are a bare
# list of values, which no key based scrubbing can reach. See config.sentry.
@on_commit_task()
def huey_import_user_ft_data(*, user, token, triggers_context=None):
    # The triggers_context is provided by the view triggering this task
    with triggers.connection_wrapper():
        import_user_ft_data(user, token, triggers_context)
