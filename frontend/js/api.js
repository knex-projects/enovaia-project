const JSON_HEADERS = { "Content-Type": "application/json" };

async function answered(response) {
  if (!response.ok) throw new Error(`the API answered ${response.status}`);
  return response.json();
}

export async function requestIndication(ruling, lawsuit, signal) {
  const response = await fetch("/v1/indications", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ ruling, lawsuit }),
    signal,
  });
  return answered(response);
}

export async function loadCatalog(signal) {
  return answered(await fetch("/v1/obfs", { signal }));
}

async function reviewOutcome(response) {
  if (response.ok) return { status: "saved", outcome: (await response.json()).outcome };
  if (response.status !== 409) return { status: "failed" };
  const { detail } = await response.json();
  if (typeof detail === "string") return { status: "already_reviewed" };
  return { status: "conflict", cases: detail.conflicting_cases };
}

export async function saveReview({ suggestionId, obfs, reviewer, supersedesCaseId = null }) {
  try {
    const response = await fetch("/v1/corrections", {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({
        suggestion_id: suggestionId,
        obfs,
        reviewer,
        supersedes_case_id: supersedesCaseId,
      }),
    });
    return await reviewOutcome(response);
  } catch {
    return { status: "failed" };
  }
}
