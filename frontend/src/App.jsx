import { useEffect, useState } from "react";

const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "/api";

function App() {
  const [prompt, setPrompt] = useState("");
  const [message, setMessage] = useState("");
  const [videoUrl, setVideoUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [generatedCode, setGeneratedCode] = useState("");
  const [authenticated, setAuthenticated] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);
  const [password, setPassword] = useState("");

  useEffect(() => {
    fetch(`${BACKEND_URL}/auth/session`, { credentials: "include" })
      .then((response) => response.json())
      .then((data) => setAuthenticated(Boolean(data.authenticated)))
      .catch(() => setMessage("Could not connect to the animation service."))
      .finally(() => setAuthChecked(true));
  }, []);

  async function handleLogin(event) {
    event.preventDefault();
    setMessage("");
    try {
      const response = await fetch(`${BACKEND_URL}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ password }),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || "Sign-in failed.");
      }
      setAuthenticated(true);
      setPassword("");
    } catch (error) {
      setMessage(`Error: ${error.message}`);
    }
  }

  async function handleLogout() {
    await fetch(`${BACKEND_URL}/auth/logout`, {
      method: "POST",
      credentials: "include",
    });
    setAuthenticated(false);
    setVideoUrl("");
    setGeneratedCode("");
  }

  async function handleGenerate() {
    if (!prompt.trim()) {
      setMessage("Please enter an animation prompt.");
      return;
    }

    setLoading(true);
    setMessage("Generating and rendering your animation...");
    setVideoUrl("");
    setGeneratedCode("");

    try {
      const response = await fetch(`${BACKEND_URL}/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body: JSON.stringify({ prompt }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Animation generation failed.");
      }

      const jobId = data.job_id;
      if (!jobId) {
        throw new Error("The backend did not return a job ID.");
      }

      setMessage("Your animation is queued...");

      const deadline = Date.now() + 540_000;
      while (Date.now() < deadline) {
        await new Promise((resolve) => window.setTimeout(resolve, 1500));

        const statusResponse = await fetch(`${BACKEND_URL}/jobs/${jobId}`, {
          credentials: "include",
        });
        const statusData = await statusResponse.json();

        if (!statusResponse.ok) {
          throw new Error(statusData.detail || "Could not check animation status.");
        }

        setMessage(
          statusData.status === "generating"
            ? "Generating Manim code..."
            : statusData.status === "rendering"
              ? "Rendering your animation..."
              : statusData.message || "Processing...",
        );

        if (statusData.status === "completed") {
          setGeneratedCode(statusData.code || "");
          setVideoUrl(
            statusData.video_url.startsWith("http")
              ? statusData.video_url
              : `${BACKEND_URL}${statusData.video_url}`,
          );
          setMessage(statusData.message || "Animation rendered successfully.");
          return;
        }

        if (statusData.status === "failed") {
          throw new Error(statusData.message);
        }
      }

      throw new Error("Animation generation timed out.");
    } catch (error) {
      setMessage(`Error: ${error.message}`);
    } finally {
      setLoading(false);
    }
  }

  if (!authChecked) {
    return <main><p>Connecting to the animation service...</p></main>;
  }

  if (!authenticated) {
    return (
      <main>
        <h1>AI Animation Generator</h1>
        <p>Sign in to create animations.</p>
        <form onSubmit={handleLogin}>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            placeholder="App password"
            required
          />
          <button type="submit">Sign in</button>
        </form>
        <p role="status">{message}</p>
      </main>
    );
  }

  return (
    <main>
      <header>
        <h1>AI Animation Generator</h1>
        <button type="button" onClick={handleLogout}>Sign out</button>
      </header>
      <p>Ask a maths, coding, or algorithm question to learn through an animation.</p>

      <textarea
        value={prompt}
        onChange={(event) => setPrompt(event.target.value)}
        placeholder="Example: Explain 3/4 + 1/2, trace a Python loop, or show quicksort on [5, 2, 8, 1]"
        rows={5}
      />

      <br />

      <button onClick={handleGenerate} disabled={loading}>
        {loading ? "Generating..." : "Generate"}
      </button>

      <p>{message}</p>

      {videoUrl && (
        <section>
          <h2>Your animation</h2>
          <video
            key={videoUrl}
            src={videoUrl}
            controls
            width="640"
          >
            Your browser does not support video playback.
          </video>
          <p>
            <a href={videoUrl} download>
              Download video
            </a>
          </p>
        </section>
      )}

      {generatedCode && (
        <details>
          <summary>View generated Manim code</summary>
          <pre style={{ whiteSpace: "pre-wrap", textAlign: "left" }}>
            {generatedCode}
          </pre>
        </details>
      )}
    </main>
  );
}

export default App;