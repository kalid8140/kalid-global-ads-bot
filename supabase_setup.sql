-- ============================================================================
-- KALID PRIVATE SMM TEST BOT (@KalidSMMBot) - SUPABASE SCHEMA SETUP
-- Run this entire script inside the Supabase SQL Editor.
-- ============================================================================

-- 1. Admin Settings (Single-owner configuration, language, simulation defaults)
CREATE TABLE IF NOT EXISTS public.smm_admin_settings (
    admin_id BIGINT PRIMARY KEY,
    language TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'om', 'am')),
    currency TEXT NOT NULL DEFAULT 'ETB',
    default_step_percent INT NOT NULL DEFAULT 25 CHECK (default_step_percent BETWEEN 1 AND 100),
    strict_url_validation BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Testing Projects (Organize campaigns/links into separate test projects)
CREATE TABLE IF NOT EXISTS public.smm_testing_projects (
    id BIGSERIAL PRIMARY KEY,
    project_code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Paused', 'Archived')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Platform Links (Saved URLs validated and categorized by platform)
CREATE TABLE IF NOT EXISTS public.smm_platform_links (
    id BIGSERIAL PRIMARY KEY,
    link_code TEXT UNIQUE NOT NULL,
    project_id BIGINT REFERENCES public.smm_testing_projects(id) ON DELETE SET NULL,
    platform TEXT NOT NULL,
    url TEXT NOT NULL,
    normalized_handle TEXT DEFAULT '',
    label TEXT DEFAULT '',
    api_metric_note TEXT DEFAULT 'Public API metrics unavailable without authorized OAuth/API key; manual baseline mode active.',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_smm_links_platform ON public.smm_platform_links(platform);
CREATE INDEX IF NOT EXISTS idx_smm_links_project ON public.smm_platform_links(project_id);

-- 4. Test Services (Simulation rate card per category & platform)
CREATE TABLE IF NOT EXISTS public.smm_test_services (
    id BIGSERIAL PRIMARY KEY,
    service_code TEXT UNIQUE NOT NULL,
    category TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'All',
    name_en TEXT NOT NULL,
    name_om TEXT NOT NULL,
    name_am TEXT NOT NULL,
    rate_per_1000 NUMERIC(12, 2) NOT NULL DEFAULT 100.00,
    min_qty INT NOT NULL DEFAULT 10,
    max_qty INT NOT NULL DEFAULT 1000000,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Simulated Orders (Strictly local TEST DATA simulations)
CREATE TABLE IF NOT EXISTS public.smm_simulated_orders (
    id BIGSERIAL PRIMARY KEY,
    order_code TEXT UNIQUE NOT NULL,
    project_id BIGINT REFERENCES public.smm_testing_projects(id) ON DELETE SET NULL,
    link_id BIGINT REFERENCES public.smm_platform_links(id) ON DELETE SET NULL,
    platform TEXT NOT NULL,
    target_url TEXT NOT NULL,
    service_category TEXT NOT NULL,
    service_name TEXT NOT NULL,
    quantity INT NOT NULL CHECK (quantity > 0),
    delivered_quantity INT NOT NULL DEFAULT 0 CHECK (delivered_quantity >= 0),
    completion_percent INT NOT NULL DEFAULT 0 CHECK (completion_percent BETWEEN 0 AND 100),
    rate_per_1000 NUMERIC(12, 2) NOT NULL,
    simulated_cost NUMERIC(12, 2) NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending'
        CHECK (status IN ('Pending', 'In Progress', 'Completed', 'Partial', 'Cancelled')),
    is_test_data BOOLEAN NOT NULL DEFAULT TRUE,
    notes TEXT DEFAULT '[TEST DATA - LOCAL SIMULATION ONLY]',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_smm_orders_platform ON public.smm_simulated_orders(platform);
CREATE INDEX IF NOT EXISTS idx_smm_orders_status ON public.smm_simulated_orders(status);
CREATE INDEX IF NOT EXISTS idx_smm_orders_project ON public.smm_simulated_orders(project_id);

-- 6. Test History (Audit log of all simulations, status transitions, and link actions)
CREATE TABLE IF NOT EXISTS public.smm_test_history (
    id BIGSERIAL PRIMARY KEY,
    order_code TEXT,
    action_type TEXT NOT NULL,
    platform TEXT DEFAULT 'System',
    summary TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_smm_history_created ON public.smm_test_history(created_at DESC);

-- 7. Analytics Snapshots (Saved daily/on-demand summary reports)
CREATE TABLE IF NOT EXISTS public.smm_analytics_snapshots (
    id BIGSERIAL PRIMARY KEY,
    snapshot_code TEXT UNIQUE NOT NULL,
    total_projects INT NOT NULL DEFAULT 0,
    total_orders INT NOT NULL DEFAULT 0,
    completed_orders INT NOT NULL DEFAULT 0,
    pending_orders INT NOT NULL DEFAULT 0,
    cancelled_orders INT NOT NULL DEFAULT 0,
    total_simulated_cost NUMERIC(14, 2) NOT NULL DEFAULT 0,
    breakdown_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Enable Row Level Security (Service Role Key bypasses RLS safely on backend)
ALTER TABLE public.smm_admin_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smm_testing_projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smm_platform_links ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smm_test_services ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smm_simulated_orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smm_test_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.smm_analytics_snapshots ENABLE ROW LEVEL SECURITY;

-- Default Project Seed
INSERT INTO public.smm_testing_projects (project_code, name, description, status)
VALUES (
    'PRJ-DEFAULT',
    'Default SMM Sandbox',
    'Primary local simulation project for workflow & pricing validation [TEST DATA].',
    'Active'
)
ON CONFLICT (project_code) DO NOTHING;

-- Default Simulation Service Categories Seed (All 8 Required Categories)
INSERT INTO public.smm_test_services
    (service_code, category, platform, name_en, name_om, name_am, rate_per_1000, min_qty, max_qty, is_active)
VALUES
    ('SRV-VIEWS', 'Views', 'All',
     '[TEST] Video / Post Views Simulation',
     '[TEST] Yaalii Mul''ata Viidiyoo / Maxxansaa',
     '[TEST] የቪዲዮ / ፖስት እይታ ሙከራ',
     45.00, 100, 1000000, TRUE),

    ('SRV-FOLLOW', 'Followers', 'All',
     '[TEST] Profile / Page Followers Simulation',
     '[TEST] Yaalii Hordoftoota Fuulaa',
     '[TEST] የተከታዮች ሙከራ',
     180.00, 50, 500000, TRUE),

    ('SRV-SUBS', 'Subscribers', 'All',
     '[TEST] Channel Subscribers Simulation',
     '[TEST] Yaalii Maamiltoota Chaanaalii',
     '[TEST] የቻናል ሰብስክራይበር ሙከራ',
     250.00, 50, 500000, TRUE),

    ('SRV-LIKES', 'Likes', 'All',
     '[TEST] Post / Video Likes Simulation',
     '[TEST] Yaalii Jaallattoota (Likes)',
     '[TEST] የላይክ (Likes) ሙከራ',
     65.00, 50, 500000, TRUE),

    ('SRV-COMM', 'Comments', 'All',
     '[TEST] Custom Comments Simulation',
     '[TEST] Yaalii Yaada (Comments)',
     '[TEST] የአስተያየት (Comments) ሙከራ',
     320.00, 10, 50000, TRUE),

    ('SRV-SHARE', 'Shares', 'All',
     '[TEST] Post / Video Shares Simulation',
     '[TEST] Yaalii Qoodinsa (Shares)',
     '[TEST] የሼር (Shares) ሙከራ',
     90.00, 50, 250000, TRUE),

    ('SRV-CHMEM', 'Channel Members', 'Telegram',
     '[TEST] Telegram Channel Members Simulation',
     '[TEST] Yaalii Miseensota Chaanaalii Telegram',
     '[TEST] የቴሌግራም ቻናል አባላት ሙከራ',
     210.00, 50, 500000, TRUE),

    ('SRV-ENGAG', 'Post Engagement', 'All',
     '[TEST] Full Post Engagement Bundle Simulation',
     '[TEST] Yaalii Hirmaannaa Maxxansaa Waliigalaa',
     '[TEST] የፖስት ተሳትፎ ጥቅል ሙከራ',
     150.00, 50, 500000, TRUE)
ON CONFLICT (service_code) DO NOTHING;