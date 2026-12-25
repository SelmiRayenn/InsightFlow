CREATE TABLE IF NOT EXISTS insightflow.datasets (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid NOT NULL REFERENCES insightflow.projects(id) ON DELETE CASCADE,
 parent_id uuid REFERENCES insightflow.datasets(id) ON DELETE CASCADE,
 name text NOT NULL, csv_text text NOT NULL, request_id uuid,
 recipe jsonb NOT NULL DEFAULT '{}'::jsonb,
 created_by uuid REFERENCES insightflow.auth_profiles(id) ON DELETE SET NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS datasets_request ON insightflow.datasets(project_id,request_id);
CREATE INDEX IF NOT EXISTS datasets_project ON insightflow.datasets(project_id,created_at);
CREATE TABLE IF NOT EXISTS insightflow.experiments (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 project_id uuid NOT NULL REFERENCES insightflow.projects(id) ON DELETE CASCADE,
 dataset_id uuid NOT NULL REFERENCES insightflow.datasets(id) ON DELETE CASCADE,
 kind text NOT NULL CHECK(kind IN ('cleaning','classification')),
 config jsonb NOT NULL,
 status text NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','ready','failed')),
 result jsonb NOT NULL DEFAULT '{}'::jsonb,
 error text NOT NULL DEFAULT '',
 output_id uuid REFERENCES insightflow.datasets(id) ON DELETE SET NULL,
 created_by uuid REFERENCES insightflow.auth_profiles(id) ON DELETE SET NULL,
 created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz
);
CREATE INDEX IF NOT EXISTS experiments_queue ON insightflow.experiments(status,created_at);
CREATE TABLE IF NOT EXISTS insightflow.agent_runs (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 dataset_id uuid NOT NULL REFERENCES insightflow.datasets(id) ON DELETE CASCADE,
 actor_id uuid NOT NULL REFERENCES insightflow.auth_profiles(id) ON DELETE CASCADE,
 goal text NOT NULL, status text NOT NULL DEFAULT 'queued', stage text DEFAULT 'Waiting for worker',
 plan jsonb NOT NULL DEFAULT '{}', output_id uuid REFERENCES insightflow.datasets(id) ON DELETE SET NULL,
 created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_plan ON insightflow.agent_runs(dataset_id,actor_id)
 WHERE status IN ('queued','running','review');
ALTER TABLE insightflow.agent_runs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON insightflow.agent_runs FROM PUBLIC;
CREATE TABLE IF NOT EXISTS insightflow.reviews (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), dataset_id uuid NOT NULL REFERENCES insightflow.datasets(id) ON DELETE CASCADE,
 author_id uuid REFERENCES insightflow.auth_profiles(id) ON DELETE SET NULL,
 decision text NOT NULL CHECK(decision IN ('comment','approved','rejected')),
 message text NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS insightflow.audit_events (
 id bigserial PRIMARY KEY, project_id uuid NOT NULL REFERENCES insightflow.projects(id) ON DELETE CASCADE,
 actor_id uuid REFERENCES insightflow.auth_profiles(id) ON DELETE SET NULL,
 action text NOT NULL, details jsonb NOT NULL DEFAULT '{}'::jsonb, created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE insightflow.datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE insightflow.experiments ENABLE ROW LEVEL SECURITY;
ALTER TABLE insightflow.reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE insightflow.audit_events ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON insightflow.datasets, insightflow.experiments, insightflow.reviews, insightflow.audit_events FROM PUBLIC;

CREATE TABLE IF NOT EXISTS insightflow.preferences (
 project_id uuid REFERENCES insightflow.projects(id) ON DELETE CASCADE,
 actor_id uuid REFERENCES insightflow.auth_profiles(id) ON DELETE CASCADE,
 enabled boolean NOT NULL DEFAULT true, counts jsonb NOT NULL DEFAULT '{}',
 PRIMARY KEY(project_id,actor_id)
);
CREATE TABLE IF NOT EXISTS insightflow.turns (
 id bigserial PRIMARY KEY, dataset_id uuid NOT NULL REFERENCES insightflow.datasets(id) ON DELETE CASCADE,
 actor_id uuid NOT NULL REFERENCES insightflow.auth_profiles(id) ON DELETE CASCADE,
 question text NOT NULL, answer text NOT NULL, created_at timestamptz DEFAULT now()
);
CREATE INDEX IF NOT EXISTS turn_history ON insightflow.turns(dataset_id,actor_id,id);
ALTER TABLE insightflow.preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE insightflow.turns ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON insightflow.preferences, insightflow.turns FROM PUBLIC;

CREATE TABLE IF NOT EXISTS insightflow.scientific_models (
 project_id uuid REFERENCES insightflow.projects(id) ON DELETE CASCADE,
 actor_id uuid REFERENCES insightflow.auth_profiles(id) ON DELETE CASCADE,
 enabled boolean NOT NULL DEFAULT false,
 revision int NOT NULL DEFAULT 0,
 metrics jsonb NOT NULL DEFAULT '{}',
 PRIMARY KEY(project_id,actor_id)
);
CREATE TABLE IF NOT EXISTS insightflow.scientific_trials (
 id bigserial PRIMARY KEY,
 project_id uuid NOT NULL, actor_id uuid NOT NULL,
 family text NOT NULL, signature text NOT NULL, x jsonb NOT NULL, y jsonb NOT NULL,
 FOREIGN KEY(project_id,actor_id) REFERENCES insightflow.scientific_models(project_id,actor_id) ON DELETE CASCADE,
 UNIQUE(project_id,actor_id,signature)
);
ALTER TABLE insightflow.scientific_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE insightflow.scientific_trials ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON insightflow.scientific_models, insightflow.scientific_trials FROM PUBLIC;
