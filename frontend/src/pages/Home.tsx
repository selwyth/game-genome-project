import { useState, useRef, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { lookupGame, classifyGame, searchGames, reclassifyGame } from "../api";
import type { Game } from "../types";
import GameCard from "../components/GameCard";

type State =
  | { phase: "idle" }
  | { phase: "not-found"; name: string }
  | { phase: "classifying" }
  | { phase: "done"; game: Game }
  | { phase: "error"; message: string };

export default function Home() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [query, setQuery] = useState(searchParams.get("game") ?? "");
  const [state, setState] = useState<State>({ phase: "idle" });
  const [uploadPassword, setUploadPassword] = useState("");
  // Set when this browser tab has signed in on the Admin page (see Admin.tsx).
  const adminToken = sessionStorage.getItem("ggp_admin_token") ?? "";
  const [bggId, setBggId] = useState("");
  const [feedback, setFeedback] = useState("");
  const [reclassifying, setReclassifying] = useState(false);
  const [feedbackError, setFeedbackError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [activeSuggestion, setActiveSuggestion] = useState(-1);
  const suggestTimeout = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Auto-search when ?game= param is present
  useEffect(() => {
    const name = searchParams.get("game");
    if (name) {
      setQuery(name);
      doSearch(name);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams.get("game")]);

  function handleQueryChange(val: string) {
    setQuery(val);
    setState({ phase: "idle" });
    setActiveSuggestion(-1);
    if (suggestTimeout.current) clearTimeout(suggestTimeout.current);
    if (!val.trim()) { setSuggestions([]); setShowSuggestions(false); return; }
    suggestTimeout.current = setTimeout(async () => {
      const results = await searchGames(val);
      setSuggestions(results);
      setShowSuggestions(results.length > 0);
    }, 200);
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (!showSuggestions) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveSuggestion((i) => Math.min(i + 1, suggestions.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveSuggestion((i) => Math.max(i - 1, -1));
    } else if (e.key === "Enter" && activeSuggestion >= 0) {
      e.preventDefault();
      selectSuggestion(suggestions[activeSuggestion]);
    } else if (e.key === "Escape") {
      setShowSuggestions(false);
    }
  }

  function selectSuggestion(name: string) {
    setQuery(name);
    setShowSuggestions(false);
    setSuggestions([]);
    setSearchParams({ game: name });
    doSearch(name);
  }

  async function doSearch(name: string) {
    if (!name.trim()) return;
    setState({ phase: "classifying" });
    try {
      const game = await lookupGame(name.trim());
      setState(game ? { phase: "done", game } : { phase: "not-found", name: name.trim() });
    } catch (err: unknown) {
      setState({ phase: "error", message: String(err) });
    }
  }

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    setSearchParams(query.trim() ? { game: query.trim() } : {});
    await doSearch(query);
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    if (state.phase !== "not-found") return;
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    setState({ phase: "classifying" });
    try {
      const game = await classifyGame(state.name, Number(bggId), file, uploadPassword || undefined);
      setState({ phase: "done", game });
    } catch (err: unknown) {
      setState({ phase: "error", message: String(err) });
    }
  }

  async function handleReclassify(e: React.FormEvent) {
    e.preventDefault();
    if (state.phase !== "done") return;
    if (!feedback.trim()) return;
    setReclassifying(true);
    setFeedbackError("");
    try {
      const game = await reclassifyGame(
        state.game.id,
        feedback.trim(),
        uploadPassword || undefined,
        adminToken || undefined
      );
      setState({ phase: "done", game });
      setFeedback("");
    } catch (err: unknown) {
      setFeedbackError(err instanceof Error ? err.message : String(err));
    } finally {
      setReclassifying(false);
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-3xl font-bold mb-1">Board Game Taxonomy</h1>
        <p className="text-slate-500">
          Look up any game to see its format, genres, and mechanisms.
        </p>
      </div>

      <form onSubmit={handleSearch} className="flex gap-2">
        <div className="relative flex-1">
          <input
            type="text"
            value={query}
            onChange={(e) => handleQueryChange(e.target.value)}
            onKeyDown={handleKeyDown}
            onBlur={() => setTimeout(() => setShowSuggestions(false), 150)}
            onFocus={() => suggestions.length > 0 && setShowSuggestions(true)}
            placeholder="e.g. Pandemic"
            className="w-full rounded-lg border border-slate-300 px-4 py-2.5 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          {showSuggestions && (
            <ul className="absolute z-10 mt-1 w-full rounded-lg border border-slate-200 bg-white shadow-lg text-sm overflow-hidden">
              {suggestions.map((name, i) => (
                <li
                  key={name}
                  onMouseDown={() => selectSuggestion(name)}
                  className={`px-4 py-2.5 cursor-pointer ${i === activeSuggestion ? "bg-blue-50 text-blue-700" : "hover:bg-slate-50"}`}
                >
                  {name}
                </li>
              ))}
            </ul>
          )}
        </div>
        <button
          type="submit"
          disabled={state.phase === "classifying"}
          className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {state.phase === "classifying" ? "Looking up…" : "Search"}
        </button>
      </form>

      {state.phase === "not-found" && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 space-y-4">
          <p className="text-sm text-amber-800">
            <strong>{state.name}</strong> isn't in the database yet. Upload its rulebook (PDF)
            to classify it.
          </p>
          <form onSubmit={handleUpload} className="flex flex-col gap-3">
            <input
              type="number"
              placeholder="BGG ID (required)"
              value={bggId}
              onChange={(e) => setBggId(e.target.value)}
              required
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,application/pdf"
              required
              className="text-sm text-slate-600 file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-sm file:font-medium"
            />
            <input
              type="password"
              placeholder="Upload password"
              value={uploadPassword}
              onChange={(e) => setUploadPassword(e.target.value)}
              className="rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
            <button
              type="submit"
              className="self-start rounded-lg bg-amber-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-amber-700"
            >
              Classify with AI
            </button>
          </form>
        </div>
      )}

      {state.phase === "classifying" && (
        <div className="flex items-center gap-3 text-slate-500">
          <Spinner />
          <span className="text-sm">Looking up…</span>
        </div>
      )}

      {state.phase === "done" && (
        <>
          <GameCard game={state.game} />

          {state.game.has_rulebook && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 space-y-3">
              <div>
                <p className="text-sm font-semibold">Not quite right?</p>
                <p className="text-xs text-slate-500 mt-0.5">
                  Describe what to change and Claude will re-classify from the same rulebook.
                </p>
              </div>
              <form onSubmit={handleReclassify} className="space-y-3">
                <textarea
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  rows={3}
                  placeholder="e.g. This is really a Set Collection game, not Area Control — the map is incidental. Also the auction only happens once per round."
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                />
                {!adminToken && (
                  <input
                    type="password"
                    placeholder="Upload password"
                    value={uploadPassword}
                    onChange={(e) => setUploadPassword(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
                  />
                )}
                {feedbackError && <p className="text-sm text-red-600">{feedbackError}</p>}
                <button
                  type="submit"
                  disabled={reclassifying || !feedback.trim()}
                  className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {reclassifying ? "Re-classifying…" : "Re-classify with feedback"}
                </button>
              </form>
            </div>
          )}
        </>
      )}

      {state.phase === "error" && (
        <p className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {state.message}
        </p>
      )}
    </div>
  );
}

function Spinner() {
  return (
    <svg className="h-5 w-5 animate-spin text-blue-500" viewBox="0 0 24 24" fill="none">
      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4l3-3-3-3v4a8 8 0 00-8 8h4z" />
    </svg>
  );
}
