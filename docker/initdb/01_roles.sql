-- Runs once, when the pgdata volume is first created.
-- Roles are cluster-wide. Table-level GRANTs are applied by the seed script
-- after it creates helios_demo (see seed/), so they are captured in the
-- helios_seed template and survive every reset.

-- helios_ro: SELECT only. Used by the agent's read_table_sample and report reads.
CREATE ROLE helios_ro LOGIN PASSWORD 'helios_ro';

-- helios_exec: used ONLY by app/eye/dryrun.py and app/executor/.
-- The agent package must never see this DSN.
CREATE ROLE helios_exec LOGIN PASSWORD 'helios_exec';
