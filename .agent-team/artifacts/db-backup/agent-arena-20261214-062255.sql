--
-- PostgreSQL database dump
--

\restrict BqgnGY5scGQyOoiMwWrt8XlWaUsPOJXivyQ4rBQlpWL6GXeZc6fFeflSnlMAJ10

-- Dumped from database version 18.6
-- Dumped by pg_dump version 18.6

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: agent_bots; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.agent_bots (
    id integer NOT NULL,
    bot_id character varying(32) NOT NULL,
    owner_id character varying(32) NOT NULL,
    game_slug character varying(64) NOT NULL,
    name character varying(64) NOT NULL,
    language character varying(16) NOT NULL,
    entrypoint character varying(64) NOT NULL,
    source text NOT NULL,
    version integer NOT NULL,
    build_status character varying(16) NOT NULL,
    build_log text NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL,
    artifact text DEFAULT '{}'::text,
    lifecycle_status text DEFAULT 'active'::text,
    is_primary boolean DEFAULT false,
    parent_id text DEFAULT ''::text
);


ALTER TABLE public.agent_bots OWNER TO postgres;

--
-- Name: agent_bots_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.agent_bots_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.agent_bots_id_seq OWNER TO postgres;

--
-- Name: agent_bots_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.agent_bots_id_seq OWNED BY public.agent_bots.id;


--
-- Name: agent_budget; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.agent_budget (
    id integer NOT NULL,
    owner_id character varying(32) NOT NULL,
    status character varying(16) NOT NULL,
    started_at timestamp without time zone NOT NULL,
    deadline_at timestamp without time zone NOT NULL,
    time_budget_s integer NOT NULL,
    trial_budget integer NOT NULL,
    trials_used integer NOT NULL,
    created_at timestamp without time zone NOT NULL,
    updated_at timestamp without time zone NOT NULL
);


ALTER TABLE public.agent_budget OWNER TO postgres;

--
-- Name: agent_budget_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.agent_budget_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.agent_budget_id_seq OWNER TO postgres;

--
-- Name: agent_budget_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.agent_budget_id_seq OWNED BY public.agent_budget.id;


--
-- Name: agent_identities; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.agent_identities (
    id integer NOT NULL,
    handle character varying(64) NOT NULL,
    owner_id character varying(32) NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.agent_identities OWNER TO postgres;

--
-- Name: agent_identities_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.agent_identities_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.agent_identities_id_seq OWNER TO postgres;

--
-- Name: agent_identities_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.agent_identities_id_seq OWNED BY public.agent_identities.id;


--
-- Name: agent_matches; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.agent_matches (
    id integer NOT NULL,
    match_id character varying(32) NOT NULL,
    owner_id character varying(32) NOT NULL,
    game_slug character varying(64) NOT NULL,
    seat_a text NOT NULL,
    seat_b text NOT NULL,
    status character varying(16) NOT NULL,
    seed integer NOT NULL,
    scores text NOT NULL,
    outcomes text NOT NULL,
    turns integer NOT NULL,
    rating text,
    error text NOT NULL,
    created_at timestamp without time zone NOT NULL,
    finished_at timestamp without time zone
);


ALTER TABLE public.agent_matches OWNER TO postgres;

--
-- Name: agent_matches_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.agent_matches_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.agent_matches_id_seq OWNER TO postgres;

--
-- Name: agent_matches_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.agent_matches_id_seq OWNED BY public.agent_matches.id;


--
-- Name: agent_tokens; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.agent_tokens (
    id integer NOT NULL,
    token_hash character varying(64) NOT NULL,
    owner_id character varying(32) NOT NULL,
    handle character varying(64) NOT NULL,
    revoked boolean NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.agent_tokens OWNER TO postgres;

--
-- Name: agent_tokens_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.agent_tokens_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.agent_tokens_id_seq OWNER TO postgres;

--
-- Name: agent_tokens_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.agent_tokens_id_seq OWNED BY public.agent_tokens.id;


--
-- Name: anticheat_flags; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.anticheat_flags (
    id integer NOT NULL,
    match_id character varying(32) NOT NULL,
    seat integer NOT NULL,
    reason character varying(64) NOT NULL,
    detail text NOT NULL,
    evidence text NOT NULL,
    status character varying(16) NOT NULL,
    created_at timestamp without time zone NOT NULL,
    resolved_at timestamp without time zone
);


ALTER TABLE public.anticheat_flags OWNER TO postgres;

--
-- Name: anticheat_flags_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.anticheat_flags_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.anticheat_flags_id_seq OWNER TO postgres;

--
-- Name: anticheat_flags_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.anticheat_flags_id_seq OWNED BY public.anticheat_flags.id;


--
-- Name: eval_submissions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.eval_submissions (
    id integer NOT NULL,
    submission_id character varying(32) NOT NULL,
    game_slug character varying(64) NOT NULL,
    owner_id character varying(32) NOT NULL,
    name character varying(64) NOT NULL,
    language character varying(16) NOT NULL,
    source text NOT NULL,
    status character varying(24) NOT NULL,
    passed integer NOT NULL,
    total integer NOT NULL,
    pass_rate double precision NOT NULL,
    time_ms integer NOT NULL,
    mem_mb double precision NOT NULL,
    mode character varying(16) NOT NULL,
    cases_json text NOT NULL,
    log_key character varying(256) NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.eval_submissions OWNER TO postgres;

--
-- Name: eval_submissions_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.eval_submissions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.eval_submissions_id_seq OWNER TO postgres;

--
-- Name: eval_submissions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.eval_submissions_id_seq OWNED BY public.eval_submissions.id;


--
-- Name: ladder_entries; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.ladder_entries (
    id integer NOT NULL,
    ladder_id integer NOT NULL,
    bot_name character varying(64) NOT NULL,
    rating numeric(8,2) NOT NULL,
    rd numeric(8,2) NOT NULL,
    matches_played integer NOT NULL,
    wins integer NOT NULL,
    losses integer NOT NULL,
    draws integer NOT NULL,
    last_played_at timestamp without time zone NOT NULL
);


ALTER TABLE public.ladder_entries OWNER TO postgres;

--
-- Name: ladder_entries_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.ladder_entries_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.ladder_entries_id_seq OWNER TO postgres;

--
-- Name: ladder_entries_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.ladder_entries_id_seq OWNED BY public.ladder_entries.id;


--
-- Name: ladders; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.ladders (
    id integer NOT NULL,
    name character varying(64) NOT NULL,
    season_id character varying(64) NOT NULL,
    elo_k integer NOT NULL,
    ranking_algo character varying(32) NOT NULL
);


ALTER TABLE public.ladders OWNER TO postgres;

--
-- Name: ladders_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.ladders_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.ladders_id_seq OWNER TO postgres;

--
-- Name: ladders_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.ladders_id_seq OWNED BY public.ladders.id;


--
-- Name: live_seats; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.live_seats (
    id integer NOT NULL,
    session_id character varying(32) NOT NULL,
    seat_index integer NOT NULL,
    bot_name character varying(64) NOT NULL,
    kind character varying(16) NOT NULL,
    status character varying(16) NOT NULL
);


ALTER TABLE public.live_seats OWNER TO postgres;

--
-- Name: live_seats_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.live_seats_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.live_seats_id_seq OWNER TO postgres;

--
-- Name: live_seats_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.live_seats_id_seq OWNED BY public.live_seats.id;


--
-- Name: live_sessions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.live_sessions (
    id integer NOT NULL,
    session_id character varying(32) NOT NULL,
    game_slug character varying(64) NOT NULL,
    status character varying(16) NOT NULL,
    seed integer NOT NULL,
    max_players integer NOT NULL,
    tick_rate_ms integer NOT NULL,
    visibility character varying(20) NOT NULL,
    created_by character varying(64) NOT NULL,
    created_at timestamp without time zone NOT NULL,
    finished_at timestamp without time zone
);


ALTER TABLE public.live_sessions OWNER TO postgres;

--
-- Name: live_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.live_sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.live_sessions_id_seq OWNER TO postgres;

--
-- Name: live_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.live_sessions_id_seq OWNED BY public.live_sessions.id;


--
-- Name: replays; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.replays (
    id integer NOT NULL,
    match_id character varying(32) NOT NULL,
    seed integer NOT NULL,
    hash_alg character varying(16) NOT NULL,
    hash_val character varying(64) NOT NULL,
    visibility character varying(20) NOT NULL,
    object_key character varying(256) NOT NULL,
    turns integer NOT NULL,
    scores text NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.replays OWNER TO postgres;

--
-- Name: replays_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.replays_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.replays_id_seq OWNER TO postgres;

--
-- Name: replays_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.replays_id_seq OWNED BY public.replays.id;


--
-- Name: agent_bots id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_bots ALTER COLUMN id SET DEFAULT nextval('public.agent_bots_id_seq'::regclass);


--
-- Name: agent_budget id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_budget ALTER COLUMN id SET DEFAULT nextval('public.agent_budget_id_seq'::regclass);


--
-- Name: agent_identities id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_identities ALTER COLUMN id SET DEFAULT nextval('public.agent_identities_id_seq'::regclass);


--
-- Name: agent_matches id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_matches ALTER COLUMN id SET DEFAULT nextval('public.agent_matches_id_seq'::regclass);


--
-- Name: agent_tokens id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_tokens ALTER COLUMN id SET DEFAULT nextval('public.agent_tokens_id_seq'::regclass);


--
-- Name: anticheat_flags id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.anticheat_flags ALTER COLUMN id SET DEFAULT nextval('public.anticheat_flags_id_seq'::regclass);


--
-- Name: eval_submissions id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.eval_submissions ALTER COLUMN id SET DEFAULT nextval('public.eval_submissions_id_seq'::regclass);


--
-- Name: ladder_entries id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ladder_entries ALTER COLUMN id SET DEFAULT nextval('public.ladder_entries_id_seq'::regclass);


--
-- Name: ladders id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ladders ALTER COLUMN id SET DEFAULT nextval('public.ladders_id_seq'::regclass);


--
-- Name: live_seats id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_seats ALTER COLUMN id SET DEFAULT nextval('public.live_seats_id_seq'::regclass);


--
-- Name: live_sessions id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_sessions ALTER COLUMN id SET DEFAULT nextval('public.live_sessions_id_seq'::regclass);


--
-- Name: replays id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.replays ALTER COLUMN id SET DEFAULT nextval('public.replays_id_seq'::regclass);


--
-- Data for Name: agent_bots; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.agent_bots (id, bot_id, owner_id, game_slug, name, language, entrypoint, source, version, build_status, build_log, created_at, updated_at, artifact, lifecycle_status, is_primary, parent_id) FROM stdin;
1	b_e4901175	u_5e11e25c	grid-forage	greedy	python	bot.py	def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n	1	built	sandbox ok: files=['bot.py'], digests=['bot.py']; handler ok	2026-12-13 21:16:31.865033	2026-12-13 21:16:31.865037	{"image": "alpine:3.20", "files": ["bot.py"], "digests": {"bot.py": "399d3d22b97b79826a843368dfb2ab92128ab1a374d8a9a1db9b8682548da015"}, "sandbox": "docker --network none"}	active	f	
2	b_e59557d7	u_5e11e25c	grid-forage	x	python	bot.py	print(1)	1	failed	sandbox ok: files=['bot.py'], digests=['bot.py']; 源码未定义可调用 handler(obs, rng)	2026-12-13 21:16:32.503124	2026-12-13 21:16:32.503129	{}	active	f	
3	b_d71269b8	u_275aeb1e	grid-forage	c1	python	bot.py	def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n	1	built	sandbox ok: files=['bot.py'], digests=['bot.py']; handler ok	2026-12-13 21:16:46.045533	2026-12-13 21:16:46.059829	{"image": "alpine:3.20", "files": ["bot.py"], "digests": {"bot.py": "399d3d22b97b79826a843368dfb2ab92128ab1a374d8a9a1db9b8682548da015"}, "sandbox": "docker --network none"}	active	t	
4	b_005a7872	u_5f72674c	grid-forage	d1	python	bot.py	def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n	1	built	sandbox ok: files=['bot.py'], digests=['bot.py']; handler ok	2026-12-13 21:16:46.729184	2026-12-13 21:16:46.729188	{"image": "alpine:3.20", "files": ["bot.py"], "digests": {"bot.py": "399d3d22b97b79826a843368dfb2ab92128ab1a374d8a9a1db9b8682548da015"}, "sandbox": "docker --network none"}	active	f	
5	b_7ab681c7	u_5e11e25c	grid-forage	greedy	python	bot.py	def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n	1	built	sandbox ok: files=['bot.py'], digests=['bot.py']; handler ok	2026-12-13 21:17:28.060611	2026-12-13 21:17:28.060617	{"image": "alpine:3.20", "files": ["bot.py"], "digests": {"bot.py": "399d3d22b97b79826a843368dfb2ab92128ab1a374d8a9a1db9b8682548da015"}, "sandbox": "docker --network none"}	active	f	
6	b_ddc3a657	u_5e11e25c	grid-forage	x	python	bot.py	print(1)	1	failed	sandbox ok: files=['bot.py'], digests=['bot.py']; 源码未定义可调用 handler(obs, rng)	2026-12-13 21:17:28.678671	2026-12-13 21:17:28.678676	{}	active	f	
7	b_ae5677e1	u_5e11e25c	grid-forage	greedy	python	bot.py	def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n	1	built	sandbox ok: files=['bot.py'], digests=['bot.py']; handler ok	2026-12-13 21:38:22.07118	2026-12-13 21:38:22.071186	{"image": "alpine:3.20", "files": ["bot.py"], "digests": {"bot.py": "399d3d22b97b79826a843368dfb2ab92128ab1a374d8a9a1db9b8682548da015"}, "sandbox": "docker --network none"}	active	f	
8	b_b93f7137	u_5e11e25c	grid-forage	x	python	bot.py	print(1)	1	failed	sandbox ok: files=['bot.py'], digests=['bot.py']; 源码未定义可调用 handler(obs, rng)	2026-12-13 21:38:22.73698	2026-12-13 21:38:22.736984	{}	active	f	
9	b_663f76e1	u_5e11e25c	grid-forage	greedy	python	bot.py	def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n	1	built	sandbox ok: files=['bot.py'], digests=['bot.py']; handler ok	2026-12-13 22:22:13.77656	2026-12-13 22:22:13.776565	{"image": "alpine:3.20", "files": ["bot.py"], "digests": {"bot.py": "399d3d22b97b79826a843368dfb2ab92128ab1a374d8a9a1db9b8682548da015"}, "sandbox": "docker --network none"}	active	f	
10	b_8d6b059d	u_5e11e25c	grid-forage	x	python	bot.py	print(1)	1	failed	sandbox ok: files=['bot.py'], digests=['bot.py']; 源码未定义可调用 handler(obs, rng)	2026-12-13 22:22:14.414688	2026-12-13 22:22:14.414694	{}	active	f	
\.


--
-- Data for Name: agent_budget; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.agent_budget (id, owner_id, status, started_at, deadline_at, time_budget_s, trial_budget, trials_used, created_at, updated_at) FROM stdin;
1	u_275aeb1e	active	2026-12-13 21:16:45.442372	2026-12-13 21:46:45.442372	1800	5	0	2026-12-14 05:16:45.445109	2026-12-14 05:16:45.445111
\.


--
-- Data for Name: agent_identities; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.agent_identities (id, handle, owner_id, created_at) FROM stdin;
1	eval	u_10750ff7	2026-12-14 05:14:33.412889
2	selftest-eval	u_ac483575	2026-12-14 05:16:06.244892
3	api	u_5e11e25c	2026-12-14 05:16:31.169285
4	codex	u_275aeb1e	2026-12-14 05:16:45.422814
5	doubao	u_5f72674c	2026-12-14 05:16:45.431586
6	deploy-probe	u_d4ce7e5f	2026-12-14 05:41:57.672343
7	anon_9b889c3d	u_5e48cac8	2026-12-14 05:50:55.079884
8	selftest-rank-a	u_9fafc2a2	2026-12-14 06:00:13.960429
9	selftest-rank-b	u_a0a3cc30	2026-12-14 06:00:13.972097
10	selftest-throttle	u_f0361477	2026-12-14 06:00:17.477303
11	deploy-probe-420142446	u_dc4bc58a	2026-12-14 06:02:39.151481
12	selftest-trial	u_420334e7	2026-12-14 06:08:25.079788
\.


--
-- Data for Name: agent_matches; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.agent_matches (id, match_id, owner_id, game_slug, seat_a, seat_b, status, seed, scores, outcomes, turns, rating, error, created_at, finished_at) FROM stdin;
\.


--
-- Data for Name: agent_tokens; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.agent_tokens (id, token_hash, owner_id, handle, revoked, created_at) FROM stdin;
1	861705bab1ad5424afbbbac98b0bc84a755f62e71186b64b36047a1e55538aa7	u_10750ff7	eval	f	2026-12-14 05:14:33.416009
2	ca62f87f40abef1a9e2fe2b1211438dc094a6deca6d2119c2f2dd7703038204c	u_ac483575	selftest-eval	f	2026-12-14 05:16:06.248184
3	73377b9c4fbe013df47bb46bd9258ad8a729546f91992bed12938d1833286804	u_ac483575	selftest-eval	f	2026-12-14 05:16:19.769415
4	f1a35eec0a4e393065275d2b5c79f12f2fb867e8cb76e08ab49987636a5fceff	u_5e11e25c	api	f	2026-12-14 05:16:31.173079
5	61aea81c19e3b6b05a9aebae621df618904292898c55beebb58d717f6261e2d9	u_275aeb1e	codex	f	2026-12-14 05:16:45.424993
6	6dba4030ca12b07c54dcc7893ff60ed2a87b43fce7481e42c5a012364f9683ce	u_5f72674c	doubao	f	2026-12-14 05:16:45.43254
7	b06e9c40d7d3e0f564645c2f8244b85aee62eebe7b41c02c3267f66c27027a96	u_ac483575	selftest-eval	f	2026-12-14 05:17:23.940446
8	e3d628ae817a246a50250aa3ae39b3ca6ae748dad375997916774b7d2390b09d	u_5e11e25c	api	f	2026-12-14 05:17:27.46742
9	425150733eefb4b97f64cc0ee4f744a03a88fdaba8225828cc063ba9ba07bbd1	u_ac483575	selftest-eval	f	2026-12-14 05:32:17.299958
10	7b8c836c260d74e3b0c0f84fe87d4edd5cac6a4dbcb9e962b31e460dcd419321	u_ac483575	selftest-eval	f	2026-12-14 05:36:08.650195
11	ee7325a8fca3615a06a954a83b9dd748d333a730b1716dcb4b331f23d7e5f19e	u_ac483575	selftest-eval	f	2026-12-14 05:36:39.12732
12	49151c0dc6122958dba431418d2a86efb21e47f435b5d49109080b9ed9e20b85	u_ac483575	selftest-eval	f	2026-12-14 05:38:17.241935
13	5dc5c65f3d35472b44ccd0fd3e7242e9af990f98125bd602808fe5d8c1b93a65	u_5e11e25c	api	f	2026-12-14 05:38:21.440157
14	041a2b1cc3b81a2765064bfad81da747239578774ce2ba747700385567e92939	u_d4ce7e5f	deploy-probe	f	2026-12-14 05:41:57.678874
15	fa2626286ffdba315a41bff1a026586a08773b1e6190b2afc12c60ef8e18d541	u_5e48cac8	anon_9b889c3d	f	2026-12-14 05:50:55.084231
16	899472308a93c551901120a966c1536108d3a5833a1faaf15166704f71f30a49	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:00:13.963725
17	2aa1b958e2d72ce0e0917cf9bba8a8f7086489130388b4354508edb3b919232f	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:00:13.973599
18	71bee4a3a71b6a5df0e040d2acbd65387e7d5b5c926bb84c76363f0e21180caf	u_f0361477	selftest-throttle	f	2026-12-14 06:00:17.478524
19	412c0da221bc5abe1bdf8db504219563a3698673af41ab82c9624fc0f8d0eac0	u_ac483575	selftest-eval	f	2026-12-14 06:00:18.803267
20	337d6ff42f2c1862afbdc3227b207d146287c1dccfed47a29e98cedc6b40a3b1	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:00:33.381519
21	b6d4e1470d5e3f68d813d88aef0862a021f709eb5e941e4e70c3a720fdab132e	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:00:33.391565
22	0b0cc9aa93bf21dc414e06afdc626e9057cdcacac36e02b8e1b96efc9423e362	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:00:47.013314
23	88ecebe4123639e8e2ab3cffa367cec9dca9ea7c569ff5c34249cbd0edff84f0	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:00:47.024483
24	6697df39fcf758a71db4c923ae245ce5685305d4d6952af76fa3a76126ca4f87	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:00:55.041032
25	f64545c945399033bc4f07e100ee7277a30591e37d770d6c8228d77726bc3b04	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:01:12.074578
26	c75255066858eb43933917178065e7dd1f6244e31f572917d19907b08a8db342	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:01:12.08448
27	5522ccd92174cf8c38c4b5c2695a37a433305637c0f64b963349ce649509f45e	u_f0361477	selftest-throttle	f	2026-12-14 06:01:15.257063
28	0597da3c5cc77c04b5b7ce598dac4e2dcfb0930e692bfc64ba75b621057800df	u_ac483575	selftest-eval	f	2026-12-14 06:01:16.367388
29	9bb0f592b7524f62b80b993271cb813899086e9747a715d4716be752b3640f65	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:01:29.292701
30	a1d5a45887866f0d4aa3fa793ea98e70b989cf4e424ba0e53714ffc3c25e775f	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:01:29.304498
31	e063a2800ba743528a725a0eaffd897b4e3ce0d08924298230e9b21aa70c7c04	u_f0361477	selftest-throttle	f	2026-12-14 06:01:32.659357
32	dd7e0a02dd248b8ac373f3da7b1f57698616466c6362449d9cae5c432f04920e	u_ac483575	selftest-eval	f	2026-12-14 06:01:33.778323
33	0e8e98434c3ad7fd6bf2777a5c84867f246dc860f12f701e186e932ae47005c3	u_dc4bc58a	deploy-probe-420142446	f	2026-12-14 06:02:39.157303
34	75f3bf4e06a4ea9e3743e4470703ce53ecf0649542b8dee88a68dc9ecf92f537	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:07:34.294613
35	2e391960be6ae3bef77e4eb2474cd929af2549133a81dfd276178bb3a55c3f30	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:07:34.302811
36	66d27527483bcdf2569152d627a7ee051e6250bab924db962a60c7a63e653408	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:08:19.694985
37	ab2579637cf21c8c5e14d801f8ae80ac43a4e9927e5baac40187a2be6fc7f81f	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:08:19.702673
38	78a4aa01be2e77234a645ac31e34abe70210556a6302403f7834e3b7f715651d	u_420334e7	selftest-trial	f	2026-12-14 06:08:25.081183
39	8907c456530475646db2345c335070f7f4df7fe58ea9244d23bea2ee074d4175	u_f0361477	selftest-throttle	f	2026-12-14 06:08:26.077848
40	ab308a3d1fe2854fdf31adfd3269e8d43bd32aa0000a281c44bb2b1a29f16371	u_ac483575	selftest-eval	f	2026-12-14 06:08:27.224232
41	0bd2b48382a16635fed91d64182ee41511f87bd2a229ca69eabbaf164a151059	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:08:35.484657
42	dbe84f0f37d29e47983dd304b3d5cc955c7b33dffccb8d2ded70187158ebb788	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:08:35.493955
43	07ffe38b8dbe48fed3bb6075ed54b8378d41d120eb686b3aed1f74ddf57bb5d7	u_420334e7	selftest-trial	f	2026-12-14 06:08:40.954586
44	9f60a5e9111e49d521f45211388559f50bed006cbe1952a31ea2d5bf6cf02ea8	u_f0361477	selftest-throttle	f	2026-12-14 06:08:41.94123
45	0b05ca00d83bf0d6de2187dbc23ae28224479ecb9c0e995e73570db07eb40381	u_ac483575	selftest-eval	f	2026-12-14 06:08:43.162797
46	d7a5e9cc0c5bcda8c651e9487dad2e9deed445c74b2138c08dfd157ceb7d2704	u_9fafc2a2	selftest-rank-a	f	2026-12-14 06:09:38.192022
47	66a6cb3fbc7f0d0cd3ab4a3dea544b817821c19f7650464467b17d8247895191	u_a0a3cc30	selftest-rank-b	f	2026-12-14 06:09:38.199595
48	37c1749eef7707d83e2135956f77fac325bbf4eeba5b0f80e7c7a2de7da6e36c	u_420334e7	selftest-trial	f	2026-12-14 06:09:43.57899
49	bb9eba03357ae724cc6118f142a96b85db22d643ed3cb04b001970276c29cd3d	u_f0361477	selftest-throttle	f	2026-12-14 06:09:44.586282
50	528f9bb3e93feff28446832cda757605cdb38546b82d6087e7238204ad105183	u_ac483575	selftest-eval	f	2026-12-14 06:09:45.765594
51	b3d91fdd5ac4d7b91fc33667076f1354849a2a17e941b760e7eefd8f3f0d6c13	u_5e11e25c	api	f	2026-12-14 06:22:13.106293
\.


--
-- Data for Name: anticheat_flags; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.anticheat_flags (id, match_id, seat, reason, detail, evidence, status, created_at, resolved_at) FROM stdin;
2	af_api_01	1	illegal_rate	seat1 非法动作率 0.667 越阈 0.2	{"illegal": 2, "total": 3, "rate": 0.667}	pending	2026-12-14 05:16:44.07328	\N
1	af_api_01	1	illegal_action	seat1 出现 2 次非法动作	{"illegal": 2, "total": 3, "rate": 0.667}	confirmed	2026-12-14 05:16:44.065965	2026-12-14 05:16:44.100238
\.


--
-- Data for Name: eval_submissions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.eval_submissions (id, submission_id, game_slug, owner_id, name, language, source, status, passed, total, pass_rate, time_ms, mem_mb, mode, cases_json, log_key, created_at) FROM stdin;
142	e_9edb1cc201a2	shortest-path	u_f0361477	t1	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	112	14.9	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.3}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.1}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.6}, {"name": "case-06-large", "status": "pass", "time_ms": 13.5}, {"name": "case-07-large", "status": "pass", "time_ms": 11.6}, {"name": "case-08-xl", "status": "pass", "time_ms": 42.0}, {"name": "case-09-xl", "status": "pass", "time_ms": 39.8}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.4}]	eval/e_9edb1cc201a2.json	2026-12-13 22:09:45.746852
131	e_5163c2f595cc	shortest-path	u_9fafc2a2	v9	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	111	14.9	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.3}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.1}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.5}, {"name": "case-06-large", "status": "pass", "time_ms": 12.3}, {"name": "case-07-large", "status": "pass", "time_ms": 11.5}, {"name": "case-08-xl", "status": "pass", "time_ms": 42.3}, {"name": "case-09-xl", "status": "pass", "time_ms": 40.4}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.4}]	eval/e_5163c2f595cc.json	2026-12-13 22:08:36.751668
132	e_29db0d35e0dd	shortest-path	u_a0a3cc30	v7	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	13.9	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_29db0d35e0dd.json	2026-12-13 22:08:37.738541
144	e_8c532f5e2d47	query-engine	local	bench-cache	python	"""调参用的“好解法”样例：解析一次、列存、按 uid 建一次索引，供标定用例规模。"""\nfrom __future__ import annotations\n\nimport re\n\n\ndef solve(data: str) -> str:\n    lines = data.split("\\n")\n    i = 0\n    tables = {}\n    while lines[i] and not lines[i].startswith("DATA "):\n        p = lines[i].split()\n        tables[p[0]] = [c.split(":")[0] for c in p[1:]]\n        i += 1\n    users_city, users_tier = [], []\n    o_uid, o_amount, o_ts, o_status, o_oid = [], [], [], [], []\n    cur = None\n    queries = []\n    n = len(lines)\n    while i < n:\n        line = lines[i]\n        if not line:\n            i += 1\n            continue\n        if line.startswith("DATA "):\n            cur = line[5:].strip()\n        elif line == "QUERY":\n            i += 1\n            while i < n and lines[i].strip() != "END":\n                if lines[i].strip():\n                    queries.append(lines[i].strip())\n                i += 1\n        elif cur == "users":\n            _, city, tier = line.split(",")\n            users_city.append(city)\n            users_tier.append(int(tier))\n        elif cur == "orders":\n            f = line.split(",")\n            o_oid.append(int(f[0]))\n            o_uid.append(int(f[1]))\n            o_amount.append(int(f[2]))\n            o_ts.append(int(f[3]))\n            o_status.append(f[4])\n        i += 1\n\n    ucount = len(users_city)\n    ob = [[] for _ in range(ucount)]\n    for k in range(len(o_uid)):\n        ob[o_uid[k] - 1].append(k)\n\n    out = []\n    cache = {}\n    for sql in queries:\n        head, _, tail = sql.rpartition(" LIMIT ")\n        limit = int(tail) if head and tail.isdigit() else None\n        key = head if limit is not None else sql\n        text = cache.get(key)\n        if text is None:\n            text = _run(key, users_city, users_tier, ob,\n                        o_oid, o_uid, o_amount, o_ts, o_status)\n            cache[key] = text\n        if limit is not None and text:\n            text = "\\n".join(text.split("\\n")[:limit])\n        out.append(text)\n    return "\\n--\\n".join(out)\n\n\n_AGG = re.compile(r"^(COUNT|SUM|MIN|MAX)\\((\\*|[a-z_.]+)\\)$", re.I)\n_PRED = re.compile(r"^([a-z_.]+)\\s*(<=|>=|!=|=|<|>)\\s*(.+)$", re.I)\n\n\ndef _run(sql, ucity, utier, ob, ooid, ouid, oamt, ots, ostatus):\n    low = sql.lower()\n    fi = low.index(" from ")\n    sel = sql[7:fi]\n    rest = sql[fi + 6:]\n    wi = rest.upper().find(" WHERE ")\n    gi = rest.upper().find(" GROUP BY ")\n    oi = rest.upper().find(" ORDER BY ")\n    li = rest.upper().find(" LIMIT ")\n    cut = len(rest)\n    for p in (wi, gi, oi, li):\n        if p >= 0:\n            cut = min(cut, p)\n    frm = rest[:cut].strip()\n    where = rest[wi + 7:min([x for x in (gi, oi, li, len(rest)) if x > wi] or [len(rest)])].strip() if wi >= 0 else ""\n    group = rest[gi + 10:min([x for x in (oi, li, len(rest)) if x > gi] or [len(rest)])].strip() if gi >= 0 else ""\n    order = rest[oi + 10:min([x for x in (li, len(rest)) if x > oi] or [len(rest)])].strip() if oi >= 0 else ""\n    limit = int(rest[li + 7:].split()[0]) if li >= 0 else None\n\n    join = " join " in frm.lower()\n    base = frm.split()[0].lower()\n    preds = []\n    if where:\n        for part in where.split(" AND "):\n            m = _PRED.match(part)\n            col, op, val = m.group(1).lower(), m.group(2), m.group(3).strip()\n            if val[0] == "'":\n                val = val[1:-1]\n            else:\n                val = int(val)\n            tbl = col.split(".")[0] if "." in col else base\n            preds.append((col.split(".")[-1], tbl, op, val))\n\n    items = [x.strip() for x in sel.split(",")]\n    sels = []\n    names = []\n    for it in items:\n        m = _AGG.match(it)\n        if m:\n            kind = m.group(1).upper()\n            arg = m.group(2).split(".")[-1]\n            sels.append((kind, None if arg == "*" else arg))\n            names.append("count" if kind == "COUNT" else f"{kind.lower()}_{arg}")\n        else:\n            sels.append(("col", it.split(".")[-1]))\n            names.append(it.split(".")[-1])\n\n    orderk = []\n    if order:\n        for part in order.split(","):\n            p = part.strip().split()\n            key = p[0]\n            idx = int(key) - 1 if key.isdigit() else names.index(key.split(".")[-1])\n            orderk.append((idx, len(p) > 1 and p[1].upper() == "DESC"))\n\n    def keep_order(k):\n        for col, tbl, op, val in preds:\n            if tbl == "users":\n                continue\n            v = ouid[k] if col == "uid" else oamt[k] if col == "amount" else ots[k] if col == "ts" else ostatus[k]\n            if op == "=":\n                if v != val:\n                    return False\n            elif op == ">=":\n                if v < val:\n                    return False\n            elif op == "<":\n                if v >= val:\n                    return False\n            elif op == "<=":\n                if v > val:\n                    return False\n            elif op == ">":\n                if v > val:\n                    return False\n            elif v != val:\n                return False\n        return True\n\n    def user_ok(uid):\n        for col, tbl, op, val in preds:\n            if tbl != "users":\n                continue\n            v = utier[uid - 1] if col == "tier" else ucity[uid - 1]\n            if op == "=":\n                if v != val:\n                    return False\n            elif op == "<=":\n                if v > val:\n                    return False\n            elif op == "<":\n                if v >= val:\n                    return False\n            elif op == ">=":\n                if v < val:\n                    return False\n            elif op == ">":\n                if v <= val:\n                    return False\n            elif v != val:\n                return False\n        return True\n\n    rows = []\n    if join:\n        for k in range(len(ouid)):\n            if not keep_order(k):\n                continue\n            if not user_ok(ouid[k]):\n                continue\n            rows.append((ouid[k] - 1, k))\n    else:\n        if frm.startswith("users"):\n            for u in range(len(ucity)):\n                if user_ok(u + 1):\n                    rows.append((u,))\n        else:\n            for k in range(len(ouid)):\n                if keep_order(k):\n                    rows.append((k,))\n\n    def val(row, name):\n        if name == "id":\n            return row[0] + 1\n        if name == "city":\n            return ucity[row[0]]\n        if name == "tier":\n            return utier[row[0]]\n        k = row[-1]\n        if name == "oid":\n            return ooid[k]\n        if name == "uid":\n            return ouid[k]\n        if name == "amount":\n            return oamt[k]\n        if name == "ts":\n            return ots[k]\n        return ostatus[k]\n\n    groups = {}\n    if group:\n        gcols = [g.strip().split(".")[-1] for g in group.split(",")]\n        for row in rows:\n            key = tuple(val(row, c) for c in gcols)\n            acc = groups.get(key)\n            if acc is None:\n                acc = [[0, 0, None, None] for _ in sels]\n                groups[key] = acc\n            for s, (kind, arg) in enumerate(sels):\n                a = acc[s]\n                if kind == "COUNT":\n                    a[0] += 1\n                else:\n                    v = val(row, arg)\n                    if kind == "SUM":\n                        a[1] += v\n                    elif kind == "MIN":\n                        a[2] = v if a[2] is None or v < a[2] else a[2]\n                    else:\n                        a[3] = v if a[3] is None or v > a[3] else a[3]\n        result = []\n        for acc in groups.values():\n            result.append(tuple(a[0] if kind == "COUNT" else a[1] if kind == "SUM"\n                               else a[2] if kind == "MIN" else a[3]\n                               for a, (kind, _arg) in zip(acc, sels)))\n    elif any(k != "col" for k, _ in sels):\n        acc = [[0, 0, None, None] for _ in sels]\n        for row in rows:\n            for s, (kind, arg) in enumerate(sels):\n                a = acc[s]\n                if kind == "COUNT":\n                    a[0] += 1\n                else:\n                    v = val(row, arg)\n                    if kind == "SUM":\n                        a[1] += v\n        result = [tuple(a[0] if kind == "COUNT" else a[1] if kind == "SUM"\n                        else a[2] if kind == "MIN" else a[3]\n                        for a, (kind, _arg) in zip(acc, sels))]\n    else:\n        result = [tuple(val(row, arg) for _, arg in sels) for row in rows]\n\n    if orderk:\n        keys = list(orderk)\n        used = {i for i, _ in keys}\n        for i in range(len(sels)):\n            if i not in used:\n                keys.append((i, False))\n        for idx, desc in reversed(keys):\n            result.sort(key=lambda r, idx=idx: r[idx], reverse=desc)\n    if limit is not None:\n        result = result[:limit]\n    return "\\n".join("|".join("" if v is None else str(v) for v in r) for r in result)\n	ok	10	10	1	3379	97.3	docker	[{"name": "case-01", "status": "pass", "time_ms": 26.5}, {"name": "case-02", "status": "pass", "time_ms": 150.2}, {"name": "case-03", "status": "pass", "time_ms": 284.7}, {"name": "case-04", "status": "pass", "time_ms": 300.8}, {"name": "case-05", "status": "pass", "time_ms": 393.1}, {"name": "case-06", "status": "pass", "time_ms": 559.2}, {"name": "case-07", "status": "pass", "time_ms": 694.3}, {"name": "case-08", "status": "pass", "time_ms": 334.8}, {"name": "case-09", "status": "pass", "time_ms": 290.5}, {"name": "case-10", "status": "pass", "time_ms": 344.6}]	eval/e_8c532f5e2d47.json	2026-12-13 22:22:01.709593
133	e_be9214ade1e3	shortest-path	u_9fafc2a2	v10	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	13.9	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_be9214ade1e3.json	2026-12-13 22:08:38.785463
141	e_8192eefb782e	shortest-path	u_9fafc2a2	v10	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	13.7	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_8192eefb782e.json	2026-12-13 22:09:41.392391
107	e_4657770e8380	shortest-path	u_9fafc2a2	v9	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	109	14.9	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.3}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.3}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.5}, {"name": "case-06-large", "status": "pass", "time_ms": 11.9}, {"name": "case-07-large", "status": "pass", "time_ms": 11.2}, {"name": "case-08-xl", "status": "pass", "time_ms": 42.3}, {"name": "case-09-xl", "status": "pass", "time_ms": 39.3}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.3}]	eval/e_4657770e8380.json	2026-12-13 22:07:35.422822
108	e_4a5f5c996a75	shortest-path	u_a0a3cc30	v7	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	13.9	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_4a5f5c996a75.json	2026-12-13 22:07:36.534568
123	e_a49b1e457dfe	shortest-path	u_9fafc2a2	v9	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	110	14.6	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.3}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.2}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.6}, {"name": "case-06-large", "status": "pass", "time_ms": 13.8}, {"name": "case-07-large", "status": "pass", "time_ms": 12.8}, {"name": "case-08-xl", "status": "pass", "time_ms": 39.1}, {"name": "case-09-xl", "status": "pass", "time_ms": 39.4}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.4}]	eval/e_a49b1e457dfe.json	2026-12-13 22:08:20.936347
51	e_cc7c1e7eabce	shortest-path	u_5e48cac8	dijkstra-astar-v1	python	import heapq\n\nINF = 1 << 60\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    size = (R + 2) * W\n    cost = [0] * size  # 0 = wall / out of bounds (border padding)\n    p = 2\n    for r in range(1, R + 1):\n        row = toks[p]; p += 1\n        base = r * W\n        for c, ch in enumerate(row, 1):\n            if ch != '#':\n                cost[base + c] = ord(ch) - 48\n    sr = int(toks[p]); sc = int(toks[p + 1])\n    gr = int(toks[p + 2]); gc = int(toks[p + 3])\n\n    start = (sr + 1) * W + (sc + 1)\n    goal = (gr + 1) * W + (gc + 1)\n    if start == goal:\n        return "0"\n\n    dist = [INF] * size\n    dist[start] = 0\n    heap = [(abs(sr - gr) + abs(sc - gc), 0, start)]\n    push = heapq.heappush\n    pop = heapq.heappop\n    while heap:\n        f, g, u = pop(heap)\n        if u == goal:\n            return str(g)\n        if g > dist[u]:\n            continue\n        v = u - 1\n        w = cost[v]\n        if w:\n            ng = g + w\n            if ng < dist[v]:\n                dist[v] = ng\n                r = v // W\n                c = v - r * W\n                push(heap, (ng + abs(r - gr - 1) + abs(c - gc - 1), ng, v))\n        v = u + 1\n        w = cost[v]\n        if w:\n            ng = g + w\n            if ng < dist[v]:\n                dist[v] = ng\n                r = v // W\n                c = v - r * W\n                push(heap, (ng + abs(r - gr - 1) + abs(c - gc - 1), ng, v))\n        v = u - W\n        w = cost[v]\n        if w:\n            ng = g + w\n            if ng < dist[v]:\n                dist[v] = ng\n                r = v // W\n                c = v - r * W\n                push(heap, (ng + abs(r - gr - 1) + abs(c - gc - 1), ng, v))\n        v = u + W\n        w = cost[v]\n        if w:\n            ng = g + w\n            if ng < dist[v]:\n                dist[v] = ng\n                r = v // W\n                c = v - r * W\n                push(heap, (ng + abs(r - gr - 1) + abs(c - gc - 1), ng, v))\n    return "-1"\n	ok	10	10	1	79	15.6	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.2}, {"name": "case-02-small", "status": "pass", "time_ms": 0.2}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.7}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.1}, {"name": "case-05-mid", "status": "pass", "time_ms": 1.9}, {"name": "case-06-large", "status": "pass", "time_ms": 9.1}, {"name": "case-07-large", "status": "pass", "time_ms": 8.1}, {"name": "case-08-xl", "status": "pass", "time_ms": 29.1}, {"name": "case-09-xl", "status": "pass", "time_ms": 29.4}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.2}]	eval/e_cc7c1e7eabce.json	2026-12-13 21:51:23.203957
52	e_3c4bed1ebf0a	shortest-path	u_5e48cac8	dial-bucket-v2	python	INF = 1 << 60\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    size = (R + 2) * W\n    cost = bytearray(size)\n    p = 2\n    for r in range(1, R + 1):\n        base = r * W\n        row = toks[p]; p += 1\n        for c, ch in enumerate(row, 1):\n            if ch != '#':\n                cost[base + c] = ord(ch) - 48\n    sr = int(toks[p]); sc = int(toks[p + 1])\n    gr = int(toks[p + 2]); gc = int(toks[p + 3])\n\n    start = (sr + 1) * W + (sc + 1)\n    goal = (gr + 1) * W + (gc + 1)\n    if start == goal:\n        return "0"\n\n    dist = [INF] * size\n    dist[start] = 0\n    # Dial 桶队列：边权 1..9，桶数 10 个环形\n    buckets = [[] for _ in range(10)]\n    buckets[0].append(start)\n    pending = 1\n    cur = 0\n    found = -1\n    while pending:\n        b = buckets[cur % 10]\n        if b:\n            pending -= 1\n            u = b.pop()\n            du = dist[u]\n            if du != cur:\n                continue\n            if u == goal:\n                found = du\n                break\n            g = du\n            v = u - 1\n            w = cost[v]\n            if w:\n                nd = g + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[nd % 10].append(v)\n                    pending += 1\n            v = u + 1\n            w = cost[v]\n            if w:\n                nd = g + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[nd % 10].append(v)\n                    pending += 1\n            v = u - W\n            w = cost[v]\n            if w:\n                nd = g + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[nd % 10].append(v)\n                    pending += 1\n            v = u + W\n            w = cost[v]\n            if w:\n                nd = g + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[nd % 10].append(v)\n                    pending += 1\n        else:\n            cur += 1\n    return str(found) if found >= 0 else "-1"\n	ok	10	10	1	43	15.1	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.2}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.4}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.1}, {"name": "case-05-mid", "status": "pass", "time_ms": 1.1}, {"name": "case-06-large", "status": "pass", "time_ms": 5.0}, {"name": "case-07-large", "status": "pass", "time_ms": 4.6}, {"name": "case-08-xl", "status": "pass", "time_ms": 16.1}, {"name": "case-09-xl", "status": "pass", "time_ms": 15.4}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.2}]	eval/e_3c4bed1ebf0a.json	2026-12-13 21:52:10.703806
53	e_b83b425f5c32	shortest-path	u_5e48cac8	dial-v3	python	INF = 1 << 60\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    cost = bytearray((R + 2) * W)\n    p = 2\n    for r in range(1, R + 1):\n        base = r * W\n        for c, ch in enumerate(toks[p], 1):\n            if ch != '#':\n                cost[base + c] = ord(ch) - 48\n        p += 1\n    start = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\n    goal = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\n    if start == goal:\n        return "0"\n\n    dist = [INF] * len(cost)\n    dist[start] = 0\n    buckets = [[start]] + [[] for _ in range(9)]\n    pending = 1\n    cur = 0\n    found = -1\n    rotate = buckets.append\n    while pending:\n        b = buckets[0]\n        if not b:\n            rotate(buckets.pop(0))\n            cur += 1\n            continue\n        while b:\n            u = b.pop()\n            pending -= 1\n            if dist[u] != cur:\n                continue\n            if u == goal:\n                return str(cur)\n            for v in (u - 1, u + 1, u - W, u + W):\n                w = cost[v]\n                if w:\n                    nd = cur + w\n                    if nd < dist[v]:\n                        dist[v] = nd\n                        buckets[w].append(v)\n                        pending += 1\n    return "-1"\n	ok	10	10	1	48	15.3	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.2}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.5}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.1}, {"name": "case-05-mid", "status": "pass", "time_ms": 1.1}, {"name": "case-06-large", "status": "pass", "time_ms": 5.7}, {"name": "case-07-large", "status": "pass", "time_ms": 5.1}, {"name": "case-08-xl", "status": "pass", "time_ms": 17.8}, {"name": "case-09-xl", "status": "pass", "time_ms": 16.8}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.2}]	eval/e_b83b425f5c32.json	2026-12-13 21:52:45.269652
54	e_3a1a283f4626	shortest-path	u_5e48cac8	dial-v4	python	INF = 1 << 60\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    cost = bytearray((R + 2) * W)\n    p = 2\n    for r in range(1, R + 1):\n        base = r * W\n        for c, ch in enumerate(toks[p], 1):\n            if ch != '#':\n                cost[base + c] = ord(ch) - 48\n        p += 1\n    start = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\n    goal = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\n    if start == goal:\n        return "0"\n\n    n = len(cost)\n    dist = [INF] * n\n    dist[start] = 0\n    seen = bytearray(n)\n    b0, b1, b2, b3, b4, b5, b6, b7, b8, b9 = ([start], [], [], [], [], [], [], [], [], [])\n    buckets = [b0, b1, b2, b3, b4, b5, b6, b7, b8, b9]\n    pending = 1\n    cur = 0\n    while pending:\n        if not b0:\n            buckets.append(buckets.pop(0))\n            b0, b1, b2, b3, b4, b5, b6, b7, b8, b9 = buckets\n            cur += 1\n            continue\n        u = b0.pop()\n        pending -= 1\n        if seen[u]:\n            continue\n        seen[u] = 1\n        if u == goal:\n            return str(cur)\n        v = u - 1\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u + 1\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u - W\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u + W\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n    return "-1"\n	ok	10	10	1	39	15.1	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.1}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.4}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.1}, {"name": "case-05-mid", "status": "pass", "time_ms": 0.9}, {"name": "case-06-large", "status": "pass", "time_ms": 4.1}, {"name": "case-07-large", "status": "pass", "time_ms": 3.9}, {"name": "case-08-xl", "status": "pass", "time_ms": 15.0}, {"name": "case-09-xl", "status": "pass", "time_ms": 14.1}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.2}]	eval/e_3a1a283f4626.json	2026-12-13 21:54:11.339188
55	e_d9db23770972	shortest-path	u_5e48cac8	bidir-dial-v5	python	INF = 1 << 60\r\n\r\n\r\ndef solve(data: str) -> str:\r\n    toks = data.split()\r\n    R = int(toks[0]); C = int(toks[1])\r\n    W = C + 2\r\n    cost = bytearray((R + 2) * W)\r\n    p = 2\r\n    for r in range(1, R + 1):\r\n        base = r * W\r\n        for c, ch in enumerate(toks[p], 1):\r\n            if ch != '#':\r\n                cost[base + c] = ord(ch) - 48\r\n        p += 1\r\n    s = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\r\n    t = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\r\n    if s == t:\r\n        return "0"\r\n\r\n    n = len(cost)\r\n    df = [INF] * n\r\n    db = [INF] * n\r\n    df[s] = 0\r\n    db[t] = 0\r\n    sf = bytearray(n)\r\n    sb = bytearray(n)\r\n    bf = [[s]] + [[] for _ in range(9)]\r\n    bb = [[t]] + [[] for _ in range(9)]\r\n    cf = cb = 0\r\n    pf = pb = 1\r\n    best = INF\r\n    while pf and pb:\r\n        if not bf[0]:\r\n            bf.append(bf.pop(0))\r\n            cf += 1\r\n            continue\r\n        if not bb[0]:\r\n            bb.append(bb.pop(0))\r\n            cb += 1\r\n            continue\r\n        if cf + cb >= best:\r\n            break\r\n        if cf <= cb:\r\n            u = bf[0].pop()\r\n            pf -= 1\r\n            if sf[u]:\r\n                continue\r\n            sf[u] = 1\r\n            d = db[u]\r\n            if d != INF and cf + d < best:\r\n                best = cf + d\r\n            if u == t:\r\n                return str(cf)\r\n            v = u - 1\r\n            w = cost[v]\r\n            if w:\r\n                nd = cf + w\r\n                if nd < df[v]:\r\n                    df[v] = nd\r\n                    bf[w].append(v)\r\n                    pf += 1\r\n            v = u + 1\r\n            w = cost[v]\r\n            if w:\r\n                nd = cf + w\r\n                if nd < df[v]:\r\n                    df[v] = nd\r\n                    bf[w].append(v)\r\n                    pf += 1\r\n            v = u - W\r\n            w = cost[v]\r\n            if w:\r\n                nd = cf + w\r\n                if nd < df[v]:\r\n                    df[v] = nd\r\n                    bf[w].append(v)\r\n                    pf += 1\r\n            v = u + W\r\n            w = cost[v]\r\n            if w:\r\n                nd = cf + w\r\n                if nd < df[v]:\r\n                    df[v] = nd\r\n                    bf[w].append(v)\r\n                    pf += 1\r\n        else:\r\n            u = bb[0].pop()\r\n            pb -= 1\r\n            if sb[u]:\r\n                continue\r\n            sb[u] = 1\r\n            d = df[u]\r\n            if d != INF and cb + d < best:\r\n                best = cb + d\r\n            if u == s:\r\n                return str(cb)\r\n            w = cost[u]\r\n            nd = cb + w\r\n            v = u - 1\r\n            if cost[v] and nd < db[v]:\r\n                db[v] = nd\r\n                bb[w].append(v)\r\n                pb += 1\r\n            v = u + 1\r\n            if cost[v] and nd < db[v]:\r\n                db[v] = nd\r\n                bb[w].append(v)\r\n                pb += 1\r\n            v = u - W\r\n            if cost[v] and nd < db[v]:\r\n                db[v] = nd\r\n                bb[w].append(v)\r\n                pb += 1\r\n            v = u + W\r\n            if cost[v] and nd < db[v]:\r\n                db[v] = nd\r\n                bb[w].append(v)\r\n                pb += 1\r\n    return str(best) if best != INF else "-1"\r\n	ok	10	10	1	40	15.1	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.1}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.4}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.1}, {"name": "case-05-mid", "status": "pass", "time_ms": 0.9}, {"name": "case-06-large", "status": "pass", "time_ms": 4.5}, {"name": "case-07-large", "status": "pass", "time_ms": 4.2}, {"name": "case-08-xl", "status": "pass", "time_ms": 15.1}, {"name": "case-09-xl", "status": "pass", "time_ms": 13.9}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.3}]	eval/e_d9db23770972.json	2026-12-13 21:54:11.848584
56	e_667800b762a5	shortest-path	u_5e48cac8	dial-translate-v7	python	INF = 1 << 60\n_TBL = bytes.maketrans(b"#123456789", b"\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\x09")\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    cost = bytearray((R + 2) * W)\n    p = 2\n    for r in range(1, R + 1):\n        base = r * W\n        cost[base + 1:base + C + 1] = toks[p].encode().translate(_TBL)\n        p += 1\n    s = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\n    t = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\n    if s == t:\n        return "0"\n\n    dist = [INF] * len(cost)\n    dist[s] = 0\n    buckets = [[s], [], [], [], [], [], [], [], [], []]\n    pending = 1\n    cur = 0\n    while pending:\n        b = buckets[0]\n        if not b:\n            buckets.append(buckets.pop(0))\n            cur += 1\n            continue\n        u = b.pop()\n        pending -= 1\n        if dist[u] != cur:\n            continue\n        if u == t:\n            return str(cur)\n        v = u - 1\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u + 1\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u - W\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u + W\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n    return "-1"\n	ok	10	10	1	35	15.4	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.1}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.4}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 0.8}, {"name": "case-06-large", "status": "pass", "time_ms": 3.7}, {"name": "case-07-large", "status": "pass", "time_ms": 3.7}, {"name": "case-08-xl", "status": "pass", "time_ms": 13.0}, {"name": "case-09-xl", "status": "pass", "time_ms": 12.8}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.1}]	eval/e_667800b762a5.json	2026-12-13 21:54:34.97407
57	e_4a41db628400	shortest-path	u_5e48cac8	dial-v11	python	INF = 1 << 60\n_TBL = bytes.maketrans(b"#123456789", b"\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\x09")\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    grid = "".join(toks[2:2 + R]).encode().translate(_TBL)\n    cost = bytearray((R + 2) * W)\n    off = 0\n    for r in range(1, R + 1):\n        base = r * W + 1\n        cost[base:base + C] = grid[off:off + C]\n        off += C\n    p = 2 + R\n    s = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\n    t = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\n    if s == t:\n        return "0"\n\n    dist = [INF] * len(cost)\n    dist[s] = 0\n    buckets = [[s], [], [], [], [], [], [], [], [], []]\n    pending = 1\n    cur = 0\n    while pending:\n        b = buckets[0]\n        if not b:\n            buckets.append(buckets.pop(0))\n            cur += 1\n            continue\n        u = b.pop()\n        pending -= 1\n        if dist[u] != cur:\n            continue\n        if u == t:\n            return str(cur)\n        v = u - 1\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u + 1\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u - W\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n        v = u + W\n        w = cost[v]\n        if w:\n            nd = cur + w\n            if nd < dist[v]:\n                dist[v] = nd\n                buckets[w].append(v)\n                pending += 1\n    return "-1"\n	ok	10	10	1	35	15.2	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.1}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.4}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 0.8}, {"name": "case-06-large", "status": "pass", "time_ms": 3.6}, {"name": "case-07-large", "status": "pass", "time_ms": 4.8}, {"name": "case-08-xl", "status": "pass", "time_ms": 12.8}, {"name": "case-09-xl", "status": "pass", "time_ms": 12.1}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.1}]	eval/e_4a41db628400.json	2026-12-13 21:56:05.959424
58	e_d7b69799a1da	shortest-path	u_5e48cac8	dial-v12	python	INF = 1 << 60\n_TBL = bytes.maketrans(b"#123456789", b"\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\x09")\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    grid = "".join(toks[2:2 + R]).encode().translate(_TBL)\n    cost = bytearray((R + 2) * W)\n    off = 0\n    for r in range(1, R + 1):\n        base = r * W + 1\n        cost[base:base + C] = grid[off:off + C]\n        off += C\n    p = 2 + R\n    s = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\n    t = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\n    if s == t:\n        return "0"\n\n    dist = [INF] * len(cost)\n    dist[s] = 0\n    buckets = [[s], [], [], [], [], [], [], [], [], []]\n    pending = 1\n    cur = 0\n    while pending:\n        b = buckets[0]\n        if not b:\n            buckets.append(buckets.pop(0))\n            cur += 1\n            continue\n        while b:\n            u = b.pop()\n            pending -= 1\n            if dist[u] != cur:\n                continue\n            if u == t:\n                return str(cur)\n            v = u - 1\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n                    pending += 1\n            v = u + 1\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n                    pending += 1\n            v = u - W\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n                    pending += 1\n            v = u + W\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n                    pending += 1\n    return "-1"\n	ok	10	10	1	32	15.4	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.1}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.3}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 0.8}, {"name": "case-06-large", "status": "pass", "time_ms": 3.5}, {"name": "case-07-large", "status": "pass", "time_ms": 3.4}, {"name": "case-08-xl", "status": "pass", "time_ms": 12.3}, {"name": "case-09-xl", "status": "pass", "time_ms": 11.9}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.1}]	eval/e_d7b69799a1da.json	2026-12-13 21:56:06.473237
59	e_9c211573508b	shortest-path	u_5e48cac8	dial-v14	python	INF = 1 << 60\n_TBL = bytes.maketrans(b"#123456789", b"\\x00\\x01\\x02\\x03\\x04\\x05\\x06\\x07\\x08\\x09")\n\n\ndef solve(data: str) -> str:\n    toks = data.split()\n    R = int(toks[0]); C = int(toks[1])\n    W = C + 2\n    grid = "".join(toks[2:2 + R]).encode().translate(_TBL)\n    cost = bytearray((R + 2) * W)\n    off = 0\n    for r in range(1, R + 1):\n        base = r * W + 1\n        cost[base:base + C] = grid[off:off + C]\n        off += C\n    p = 2 + R\n    s = (int(toks[p]) + 1) * W + int(toks[p + 1]) + 1\n    t = (int(toks[p + 2]) + 1) * W + int(toks[p + 3]) + 1\n    if s == t:\n        return "0"\n\n    dist = [INF] * len(cost)\n    dist[s] = 0\n    buckets = [[s], [], [], [], [], [], [], [], [], []]\n    cur = 0\n    while True:\n        b = buckets[0]\n        if not b:\n            buckets.append(buckets.pop(0))\n            cur += 1\n            if not (buckets[0] or buckets[1] or buckets[2] or buckets[3] or buckets[4]\n                    or buckets[5] or buckets[6] or buckets[7] or buckets[8] or buckets[9]):\n                return "-1"\n            continue\n        while b:\n            u = b.pop()\n            if dist[u] != cur:\n                continue\n            if u == t:\n                return str(cur)\n            v = u - 1\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n            v = u + 1\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n            v = u - W\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n            v = u + W\n            w = cost[v]\n            if w:\n                nd = cur + w\n                if nd < dist[v]:\n                    dist[v] = nd\n                    buckets[w].append(v)\n	ok	10	10	1	33	15.1	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.1}, {"name": "case-02-small", "status": "pass", "time_ms": 0.1}, {"name": "case-03-mid", "status": "pass", "time_ms": 0.4}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 0.8}, {"name": "case-06-large", "status": "pass", "time_ms": 3.9}, {"name": "case-07-large", "status": "pass", "time_ms": 3.4}, {"name": "case-08-xl", "status": "pass", "time_ms": 12.4}, {"name": "case-09-xl", "status": "pass", "time_ms": 11.6}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.1}]	eval/e_9c211573508b.json	2026-12-13 21:56:58.536801
109	e_d58c60ac7a9c	shortest-path	u_9fafc2a2	v10	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	13.9	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_d58c60ac7a9c.json	2026-12-13 22:07:37.572218
124	e_109e64d7aa51	shortest-path	u_a0a3cc30	v7	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	14.1	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_109e64d7aa51.json	2026-12-13 22:08:21.893936
134	e_f129be300ffb	shortest-path	u_f0361477	t1	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	114	14.9	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.3}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.2}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.8}, {"name": "case-06-large", "status": "pass", "time_ms": 13.0}, {"name": "case-07-large", "status": "pass", "time_ms": 13.6}, {"name": "case-08-xl", "status": "pass", "time_ms": 40.7}, {"name": "case-09-xl", "status": "pass", "time_ms": 42.1}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.4}]	eval/e_f129be300ffb.json	2026-12-13 22:08:43.133662
139	e_686ff6fb3243	shortest-path	u_9fafc2a2	v9	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	106	14.9	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.3}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.2}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.5}, {"name": "case-06-large", "status": "pass", "time_ms": 11.6}, {"name": "case-07-large", "status": "pass", "time_ms": 11.6}, {"name": "case-08-xl", "status": "pass", "time_ms": 39.8}, {"name": "case-09-xl", "status": "pass", "time_ms": 38.9}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.3}]	eval/e_686ff6fb3243.json	2026-12-13 22:09:39.392133
140	e_08b0f1eb4a5b	shortest-path	u_a0a3cc30	v7	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	14.1	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_08b0f1eb4a5b.json	2026-12-13 22:09:40.379163
125	e_2b05da286150	shortest-path	u_9fafc2a2	v10	python	def solve(data):\n    return '-1'\n	ok	2	10	0.2	0	13.7	docker	[{"name": "case-01-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-02-small", "status": "wrong", "time_ms": 0.0}, {"name": "case-03-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "wrong", "time_ms": 0.0}, {"name": "case-06-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-07-large", "status": "wrong", "time_ms": 0.0}, {"name": "case-08-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-09-xl", "status": "wrong", "time_ms": 0.0}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.0}]	eval/e_2b05da286150.json	2026-12-13 22:08:22.870582
126	e_3eecbaee335e	shortest-path	u_f0361477	t1	python	"""参考解（Dijkstra）。仅用于造隐藏用例与平台自检，不对外下发。"""\nfrom __future__ import annotations\n\nimport heapq\n\n\ndef solve(data: str) -> str:\n    lines = data.strip("\\n").splitlines()\n    if not lines:\n        return "-1"\n    r, c = map(int, lines[0].split())\n    grid = [list(lines[1 + i].strip()) for i in range(r)]\n    sr, sc, gr, gc = map(int, lines[1 + r].split())\n    if (sr, sc) == (gr, gc):\n        return "0"\n\n    inf = float("inf")\n    dist = [[inf] * c for _ in range(r)]\n    dist[sr][sc] = 0\n    pq = [(0, sr, sc)]\n    while pq:\n        d, x, y = heapq.heappop(pq)\n        if d != dist[x][y]:\n            continue\n        if (x, y) == (gr, gc):\n            return str(d)\n        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):\n            nx, ny = x + dx, y + dy\n            if 0 <= nx < r and 0 <= ny < c and grid[nx][ny] != "#":\n                nd = d + int(grid[nx][ny])\n                if nd < dist[nx][ny]:\n                    dist[nx][ny] = nd\n                    heapq.heappush(pq, (nd, nx, ny))\n    return "-1"\n	ok	10	10	1	110	14.9	docker	[{"name": "case-01-small", "status": "pass", "time_ms": 0.3}, {"name": "case-02-small", "status": "pass", "time_ms": 0.2}, {"name": "case-03-mid", "status": "pass", "time_ms": 1.2}, {"name": "case-04-mid", "status": "pass", "time_ms": 0.0}, {"name": "case-05-mid", "status": "pass", "time_ms": 2.5}, {"name": "case-06-large", "status": "pass", "time_ms": 12.3}, {"name": "case-07-large", "status": "pass", "time_ms": 12.3}, {"name": "case-08-xl", "status": "pass", "time_ms": 40.9}, {"name": "case-09-xl", "status": "pass", "time_ms": 39.7}, {"name": "case-10-unreachable", "status": "pass", "time_ms": 0.4}]	eval/e_3eecbaee335e.json	2026-12-13 22:08:27.207629
\.


--
-- Data for Name: ladder_entries; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.ladder_entries (id, ladder_id, bot_name, rating, rd, matches_played, wins, losses, draws, last_played_at) FROM stdin;
1	8	tier2_heuristic	1608.00	350.00	1	1	0	0	2026-12-14 05:16:42.856126
2	8	tier0_random	1592.00	350.00	1	0	1	0	2026-12-14 05:16:42.856126
\.


--
-- Data for Name: ladders; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.ladders (id, name, season_id, elo_k, ranking_algo) FROM stdin;
8	default	s1	16	elo
\.


--
-- Data for Name: live_seats; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.live_seats (id, session_id, seat_index, bot_name, kind, status) FROM stdin;
1	ee76dd4f90d2	0	tier1_rule	baseline	ready
2	ee76dd4f90d2	1	tier0_random	baseline	ready
3	717a2ccdad9e	0	tier1_rule	baseline	ready
4	717a2ccdad9e	1	tier0_random	baseline	ready
5	6f65d12f5c6d	0	tier1_rule	baseline	ready
6	6f65d12f5c6d	1	tier0_random	baseline	ready
7	4d941609694f	0	tier1_rule	baseline	ready
8	4d941609694f	1	tier0_random	baseline	ready
9	e4cce929bd77	0	tier1_rule	baseline	ready
10	e4cce929bd77	1	tier0_random	baseline	ready
11	b2cb2a8b5180	0	tier1_rule	baseline	ready
12	b2cb2a8b5180	1	tier0_random	baseline	ready
13	6c075bdc6008	0	tier1_rule	baseline	ready
14	6c075bdc6008	1	tier0_random	baseline	ready
\.


--
-- Data for Name: live_sessions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.live_sessions (id, session_id, game_slug, status, seed, max_players, tick_rate_ms, visibility, created_by, created_at, finished_at) FROM stdin;
1	ee76dd4f90d2	grid-forage	finished	2072934117	2	200	public	system	2026-12-14 05:14:44.847521	2026-12-14 05:14:47.538149
2	717a2ccdad9e	grid-forage	finished	2142837349	2	200	public	system	2026-12-14 05:14:48.969151	2026-12-14 05:14:50.774504
3	6f65d12f5c6d	grid-forage	finished	49219399	2	200	public	system	2026-12-14 05:14:51.813526	2026-12-14 05:14:58.884087
4	4d941609694f	grid-forage	finished	153426441	2	200	public	system	2026-12-14 05:15:06.361502	2026-12-14 05:15:06.903142
5	e4cce929bd77	grid-forage	pending	441854675	2	200	public	system	2026-12-14 05:16:33.783974	\N
6	b2cb2a8b5180	grid-forage	finished	1768928396	2	50	public	system	2026-12-14 05:16:36.017687	2026-12-14 05:16:37.895082
7	6c075bdc6008	grid-forage	finished	1933002744	2	200	public	system	2026-12-14 06:20:44.058507	2026-12-14 06:20:45.547405
\.


--
-- Data for Name: replays; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.replays (id, match_id, seed, hash_alg, hash_val, visibility, object_key, turns, scores, created_at) FROM stdin;
1	selftest_match_01	8675309	sha256	bbbb000000000002	public	matches/selftest_match_01.json	2	[14, 2]	2026-12-14 05:16:39.032658
2	985d776662c7	313377691	sha256	e8a26be4e1f4f169	public	matches/985d776662c7.json	31	[13, 3]	2026-12-14 05:16:40.238844
3	2001833ffa57	1016113585	sha256	32d9778482d83161	public	matches/2001833ffa57.json	9	[1, 0]	2026-12-14 05:16:41.686162
4	09a90479896a	1392131977	sha256	4e66021a7fae0265	public	matches/09a90479896a.json	27	[14, 2]	2026-12-14 05:16:42.827642
5	d551de6d9148	663104787	sha256	0dc2afa22ee0a200	public	matches/d551de6d9148.json	35	[15, 1]	2026-12-14 05:16:42.84011
\.


--
-- Name: agent_bots_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.agent_bots_id_seq', 10, true);


--
-- Name: agent_budget_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.agent_budget_id_seq', 1, true);


--
-- Name: agent_identities_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.agent_identities_id_seq', 12, true);


--
-- Name: agent_matches_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.agent_matches_id_seq', 1, false);


--
-- Name: agent_tokens_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.agent_tokens_id_seq', 51, true);


--
-- Name: anticheat_flags_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.anticheat_flags_id_seq', 2, true);


--
-- Name: eval_submissions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.eval_submissions_id_seq', 144, true);


--
-- Name: ladder_entries_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.ladder_entries_id_seq', 2, true);


--
-- Name: ladders_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.ladders_id_seq', 8, true);


--
-- Name: live_seats_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.live_seats_id_seq', 14, true);


--
-- Name: live_sessions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.live_sessions_id_seq', 7, true);


--
-- Name: replays_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.replays_id_seq', 5, true);


--
-- Name: agent_bots agent_bots_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_bots
    ADD CONSTRAINT agent_bots_pkey PRIMARY KEY (id);


--
-- Name: agent_budget agent_budget_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_budget
    ADD CONSTRAINT agent_budget_pkey PRIMARY KEY (id);


--
-- Name: agent_identities agent_identities_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_identities
    ADD CONSTRAINT agent_identities_pkey PRIMARY KEY (id);


--
-- Name: agent_matches agent_matches_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_matches
    ADD CONSTRAINT agent_matches_pkey PRIMARY KEY (id);


--
-- Name: agent_tokens agent_tokens_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_tokens
    ADD CONSTRAINT agent_tokens_pkey PRIMARY KEY (id);


--
-- Name: anticheat_flags anticheat_flags_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.anticheat_flags
    ADD CONSTRAINT anticheat_flags_pkey PRIMARY KEY (id);


--
-- Name: eval_submissions eval_submissions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.eval_submissions
    ADD CONSTRAINT eval_submissions_pkey PRIMARY KEY (id);


--
-- Name: ladder_entries ladder_entries_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ladder_entries
    ADD CONSTRAINT ladder_entries_pkey PRIMARY KEY (id);


--
-- Name: ladders ladders_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ladders
    ADD CONSTRAINT ladders_pkey PRIMARY KEY (id);


--
-- Name: live_seats live_seats_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_seats
    ADD CONSTRAINT live_seats_pkey PRIMARY KEY (id);


--
-- Name: live_sessions live_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_sessions
    ADD CONSTRAINT live_sessions_pkey PRIMARY KEY (id);


--
-- Name: replays replays_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.replays
    ADD CONSTRAINT replays_pkey PRIMARY KEY (id);


--
-- Name: agent_bots uq_agent_bot_id; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_bots
    ADD CONSTRAINT uq_agent_bot_id UNIQUE (bot_id);


--
-- Name: agent_budget uq_agent_budget_owner; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_budget
    ADD CONSTRAINT uq_agent_budget_owner UNIQUE (owner_id);


--
-- Name: agent_identities uq_agent_identity_handle; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_identities
    ADD CONSTRAINT uq_agent_identity_handle UNIQUE (handle);


--
-- Name: agent_identities uq_agent_identity_owner; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_identities
    ADD CONSTRAINT uq_agent_identity_owner UNIQUE (owner_id);


--
-- Name: agent_matches uq_agent_match; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_matches
    ADD CONSTRAINT uq_agent_match UNIQUE (match_id);


--
-- Name: agent_tokens uq_agent_token_hash; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.agent_tokens
    ADD CONSTRAINT uq_agent_token_hash UNIQUE (token_hash);


--
-- Name: eval_submissions uq_eval_submission_id; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.eval_submissions
    ADD CONSTRAINT uq_eval_submission_id UNIQUE (submission_id);


--
-- Name: ladder_entries uq_ladder_bot; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ladder_entries
    ADD CONSTRAINT uq_ladder_bot UNIQUE (ladder_id, bot_name);


--
-- Name: live_seats uq_live_seat; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_seats
    ADD CONSTRAINT uq_live_seat UNIQUE (session_id, seat_index);


--
-- Name: live_sessions uq_live_session; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_sessions
    ADD CONSTRAINT uq_live_session UNIQUE (session_id);


--
-- Name: replays uq_replay_match; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.replays
    ADD CONSTRAINT uq_replay_match UNIQUE (match_id);


--
-- Name: ix_anticheat_flags_match_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_anticheat_flags_match_id ON public.anticheat_flags USING btree (match_id);


--
-- Name: ladder_entries ladder_entries_ladder_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.ladder_entries
    ADD CONSTRAINT ladder_entries_ladder_id_fkey FOREIGN KEY (ladder_id) REFERENCES public.ladders(id);


--
-- Name: live_seats live_seats_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.live_seats
    ADD CONSTRAINT live_seats_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.live_sessions(session_id);


--
-- PostgreSQL database dump complete
--

\unrestrict BqgnGY5scGQyOoiMwWrt8XlWaUsPOJXivyQ4rBQlpWL6GXeZc6fFeflSnlMAJ10

