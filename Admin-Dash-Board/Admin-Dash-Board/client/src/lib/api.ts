export const BACKEND_URL = (import.meta.env.VITE_ARTHA_API_URL || "http://localhost:8000").replace(/\/$/, "");

export async function queryAI(question: string, context?: { columns?: string[]; rows?: number; dataset?: string }) {
  try {
    const body: any = { question };
    if (context) {
      body.context = context;
    }
    const response = await fetch(`${BACKEND_URL}/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.status === 429) {
      return {
        error: "Rate limit exceeded. Please wait a moment before asking another question.",
      };
    }
    return await response.json();
  } catch (error) {
    return {
      error:
        "Backend not reachable. Make sure backend is running on port 8000.",
    };
  }
}

type UploadResult = {rows: number; column_names: string[]} | {error: string};
export async function uploadDataset(file: File): Promise<UploadResult> {
  try {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch(`${BACKEND_URL}/upload`, { method: "POST", body: formData });
    if (response.status === 403) return {error: "Dataset uploads are locked on this API."};
    if (response.status === 413) return {error: "CSV files must be 5 MiB or smaller."};
    if (response.status === 422 || response.status === 400) return {error: "Choose a readable CSV with headers and at least one data row."};
    if (!response.ok) return {error: "The API could not save the dataset. Try again."};
    const result = await response.json();
    if (!Number.isInteger(result?.rows) || result.rows < 1 || !Array.isArray(result.column_names)
      || !result.column_names.length || !result.column_names.every((column: unknown) => typeof column === "string")) {
      return {error: "The API did not confirm the new dataset schema."};
    }
    return {rows: result.rows, column_names: result.column_names};
  } catch {
    return {error: "The upload could not be confirmed. Check the API connection and try again."};
  }
}

export async function getDatasetSummary() {
  try {
    const response = await fetch(`${BACKEND_URL}/summary`);
    return await response.json();
  } catch (error) {
    return null;
  }
}

export async function getAnalyticsData() {
  try {
    const response = await fetch(`${BACKEND_URL}/analysis`);
    return await response.json();
  } catch (error) {
    return null;
  }
}

export async function checkBackendHealth() {
  try {
    const response = await fetch(`${BACKEND_URL}/health`);
    const data = await response.json();
    return data.status === "ok";
  } catch {
    return false;
  }
}
