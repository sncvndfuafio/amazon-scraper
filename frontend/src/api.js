// frontend/src/api.js
export async function searchProducts(query) {
  try {
    const response = await fetch(`http://127.0.0.1:8000/scrape/?query=${encodeURIComponent(query)}`, {
      method: "GET",
      headers: {
        "Content-Type": "application/json",
      },
    });

    if (!response.ok) {
      throw new Error(`HTTP error! Status: ${response.status}`);
    }

    const data = await response.json();
    return data.products || [];
  } catch (error) {
    console.error("Error fetching products:", error);
    throw error;
  }
}
