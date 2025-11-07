import React, { useState } from "react";
import { searchProducts } from "./api";

function App() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    setResults([]);

    try {
      const data = await searchProducts(query);
      if (!data || data.length === 0) {
        setError("No products found.");
      } else {
        setResults(data);
      }
    } catch (err) {
      console.error(err);
      setError("Failed to fetch products. Try again later.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col items-center p-6">
      <h1 className="text-3xl font-bold mb-6">🛒 Amazon Product Scraper</h1>

      <div className="flex space-x-3 mb-6">
        <input
          type="text"
          placeholder="Enter product name..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="border border-gray-300 p-2 rounded w-80"
        />
        <button
          onClick={handleSearch}
          className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700"
        >
          Search
        </button>
      </div>

      {loading && <p>🔍 Searching products...</p>}
      {error && <p className="text-red-600">{error}</p>}

      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-6 w-full max-w-6xl">
        {results.map((product, index) => (
          <div
            key={index}
            className="bg-white shadow-md p-4 rounded-lg hover:shadow-lg transition"
          >
            <img
              src={product.image || "https://via.placeholder.com/300x300?text=Amazon+Product"}
              alt={product.title}
              className="w-full h-60 object-contain mb-3"
            />
            <h2 className="font-semibold text-lg mb-1 line-clamp-2">
              {product.title}
            </h2>
            <p className="text-green-700 font-bold mb-1">
              {product.price && product.price !== "Not available"
                ? product.price
                : "Price Not Available"}
            </p>
            <p className="text-yellow-600 text-sm">⭐ {product.rating || "No rating"}</p>
            <a
              href={product.url}
              target="_blank"
              rel="noopener noreferrer"
              className="text-blue-600 mt-3 block underline"
            >
              View on Amazon →
            </a>
          </div>
        ))}
      </div>
    </div>
  );
}

export default App;
