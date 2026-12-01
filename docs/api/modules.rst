Implemented modules
===================

Application and configuration
-----------------------------

.. automodule:: zentronic.bootstrap.application
   :members:

.. automodule:: zentronic.bootstrap.registry
   :members:

.. automodule:: zentronic.core.config
   :members:

Identity and authorization
--------------------------

.. automodule:: zentronic.subsystems.identity.service
   :members:

.. automodule:: zentronic.subsystems.identity.recovery
   :members:

.. automodule:: zentronic.subsystems.identity.security
   :members:

.. automodule:: zentronic.subsystems.identity.service_identity
   :members:

.. automodule:: zentronic.subsystems.authorization.service
   :members:

Audit, secrets, and artifacts
-----------------------------

.. automodule:: zentronic.subsystems.audit.service
   :members:

.. automodule:: zentronic.subsystems.secrets.service
   :members:

.. automodule:: zentronic.subsystems.secrets.tenant_keys
   :members:

.. automodule:: zentronic.infrastructure.secrets.interfaces
   :members:

.. automodule:: zentronic.subsystems.storage.service
   :members:

.. automodule:: zentronic.infrastructure.storage.interfaces
   :members:

.. automodule:: zentronic.infrastructure.storage.filesystem
   :members:

Tasks, events, and runtime
--------------------------

.. automodule:: zentronic.subsystems.tasks.service
   :members:

.. automodule:: zentronic.infrastructure.tasks.interfaces
   :members:

.. automodule:: zentronic.infrastructure.tasks.worker
   :members:

.. automodule:: zentronic.infrastructure.events.outbox
   :members:

.. automodule:: zentronic.subsystems.harnesses.service
   :members:

.. automodule:: zentronic.infrastructure.runtime.interfaces
   :members:

HTTP boundaries
---------------

.. automodule:: zentronic.api.errors
   :members:

.. automodule:: zentronic.api.middleware
   :members:

.. automodule:: zentronic.api.metrics
   :members:

.. automodule:: zentronic.api.service_auth
   :members:

.. automodule:: zentronic.api.v1.health
   :members:

Persistence and delivery
------------------------

.. automodule:: zentronic.infrastructure.database.engine
   :members:

.. automodule:: zentronic.infrastructure.database.session
   :members:

.. automodule:: zentronic.infrastructure.database.tenant_scope
   :members:

.. automodule:: zentronic.infrastructure.tasks.postgres
   :members:

.. automodule:: zentronic.infrastructure.email.smtp
   :members:

.. automodule:: zentronic.infrastructure.email.outbox
   :members:

Security and observability
--------------------------

.. automodule:: zentronic.subsystems.authorization.policy
   :members:

.. automodule:: zentronic.subsystems.audit.checkpoint
   :members:

.. automodule:: zentronic.infrastructure.secrets.local
   :members:

.. automodule:: zentronic.infrastructure.security.mfa
   :members:

.. automodule:: zentronic.infrastructure.security.passwords
   :members:

.. automodule:: zentronic.infrastructure.security.tokens
   :members:

.. automodule:: zentronic.observability.tracing
   :members:

HTTP routes
-----------

.. automodule:: zentronic.api.router
   :members:

.. automodule:: zentronic.api.v1.artifacts
   :members:

.. automodule:: zentronic.api.v1.auth
   :members:

.. automodule:: zentronic.api.v1.authorization
   :members:

.. automodule:: zentronic.api.v1.harnesses
   :members:

.. automodule:: zentronic.api.v1.secrets
   :members:

.. automodule:: zentronic.api.v1.service_identities
   :members:

.. automodule:: zentronic.api.v1.tasks
   :members:

Application composition
-----------------------

.. automodule:: zentronic.bootstrap.container
   :members:

.. automodule:: zentronic.bootstrap.lifespan
   :members:

.. automodule:: zentronic.bootstrap.modules
   :members:

Database schema and ownership
-----------------------------

.. automodule:: zentronic.infrastructure.database.base
   :members:
   :exclude-members: metadata

.. automodule:: zentronic.infrastructure.database.models
   :members:

.. automodule:: zentronic.infrastructure.database.models_identity
   :members:

.. automodule:: zentronic.infrastructure.database.models_security
   :members:

.. automodule:: zentronic.infrastructure.database.ownership
   :members:

Process entry points
--------------------

.. automodule:: zentronic.audit_checkpoint_main
   :members:

.. automodule:: zentronic.serve_main
   :members:

.. automodule:: zentronic.generate_keys_main
   :members:

.. automodule:: zentronic.maintenance_main
   :members:

.. automodule:: zentronic.outbox_main
   :members:

.. automodule:: zentronic.rotate_secrets_main
   :members:

.. automodule:: zentronic.worker_main
   :members:

Platform metrics
----------------

.. automodule:: zentronic.observability.metrics
   :members:

ASGI entry point
----------------

``zentronic.main`` constructs the FastAPI application at import time. The
reference below links to the factory contract instead of importing this
configuration-dependent entry point during documentation generation.

See :func:`zentronic.bootstrap.application.create_app` and
:func:`zentronic.bootstrap.lifespan.application_lifespan`.

Workflow definitions and execution
----------------------------------

.. automodule:: zentronic.subsystems.workflows.definitions
   :members:

.. automodule:: zentronic.subsystems.workflows.validation
   :members:

.. automodule:: zentronic.subsystems.workflows.service
   :members:

.. automodule:: zentronic.subsystems.workflows.execution
   :members:

.. automodule:: zentronic.subsystems.workflows.coordinator
   :members:

.. automodule:: zentronic.subsystems.workflows.handlers
   :members:

.. automodule:: zentronic.subsystems.workflows.planner
   :members:

.. automodule:: zentronic.subsystems.workflows.scheduler
   :members:

.. automodule:: zentronic.subsystems.workflows.worker
   :members:

.. automodule:: zentronic.infrastructure.database.models_workflows
   :members:
