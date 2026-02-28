import SearchPage from "./pages/SearchPage";

export default function App() {
  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      <header className="border-b border-gray-800 px-6 py-4">
        <h1 className="text-xl font-bold tracking-tight">Fast DDF</h1>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-6">
        <SearchPage />
      </main>
    </div>
  );
}
