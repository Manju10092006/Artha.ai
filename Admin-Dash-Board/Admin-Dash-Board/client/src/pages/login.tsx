import { useEffect } from "react";
import { ArrowRight, ShieldOff } from "lucide-react";
import { Link } from "wouter";
import "./landing.css";

export default function LoginPage() {
  useEffect(() => {
    const previousTitle = document.title;
    document.title = "Sign-in unavailable | Artha";
    return () => { document.title = previousTitle; };
  }, []);

  return <div className="artha-start">
    <nav aria-label="Artha navigation">
      <Link href="/" className="artha-mark">artha<span>.</span></Link>
      <Link href="/dataset-preview">Dataset workspace <ArrowRight size={16} aria-hidden="true" /></Link>
    </nav>
    <main>
      <div className="start-hero">
        <header>
          <p className="start-overline">Artha / Account access</p>
          <h1>Sign-in is unavailable.</h1>
          <p className="start-intro">Account authentication isn’t configured. Artha won’t ask for a password here or open dataset access through this page.</p>
          <Link href="/" className="start-action">Back to Artha <ArrowRight size={18} aria-hidden="true" /></Link>
        </header>
        <section className="start-panel" aria-labelledby="access-note">
          <p className="start-overline"><ShieldOff size={17} aria-hidden="true" /> Dataset access</p>
          <h2 id="access-note">Access depends on the connected API</h2>
          <p>Use the workspace to check whether the API is serving a dataset sample. No account is created by visiting the workspace.</p>
          <div className="start-controls"><Link href="/dataset-preview">Check the dataset workspace <ArrowRight size={15} aria-hidden="true" /></Link></div>
        </section>
      </div>
    </main>
    <footer>Artha Analytics <span>No account session has been created.</span></footer>
  </div>;
}
