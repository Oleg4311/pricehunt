import { useState, useCallback, useEffect } from 'react'
import SearchBar from './components/SearchBar.jsx'
import ResultsSection from './components/ResultsSection.jsx'
import Header from './components/Header.jsx'
import CorrectionBanner from './components/CorrectionBanner.jsx'
import StatsBar from './components/StatsBar.jsx'
import ErrorState from './components/ErrorState.jsx'
import styles from './App.module.css'
import { fetchDemoMode, searchProducts, STATIC_DEMO } from './utils/api.js'

const HINTS = ['Одежда', 'Шины', 'Ноутбук', 'Принтер', 'Кроссовки', 'МФУ']
// The only queries the demo data can answer.
const DEMO_HINTS = ['шины 205/55 R16', 'ноутбук', 'лазерный принтер', 'куртка зимняя мужская']

export default function App() {
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState(null)
  const [error, setError] = useState(null)
  const [activeSource, setActiveSource] = useState('all')
  const [demoMode, setDemoMode] = useState(STATIC_DEMO)

  useEffect(() => {
    fetchDemoMode().then(setDemoMode).catch(() => {})
  }, [])

  const handleSearch = useCallback(async ({ query, region }) => {
    setLoading(true)
    setError(null)
    setResults(null)
    setActiveSource('all')
    try {
      const data = await searchProducts(query, region)
      setResults(data)
    } catch (e) {
      setError(e.message || 'Ошибка при поиске')
    } finally {
      setLoading(false)
    }
  }, [])

  return (
    <div className={styles.app}>
      <div className={styles.bg}>
        <div className={styles.bgGrad1} />
        <div className={styles.bgGrad2} />
        <div className={styles.bgGrid} />
      </div>

      <Header />

      <main className={styles.main}>
        {demoMode && (
          <div className={styles.demoBanner} role="note">
            <strong>Демо-режим.</strong> Все товары, цены, продавцы и отзывы вымышлены; запросы к
            площадкам не выполняются.
          </div>
        )}

        <section className={styles.hero}>
          <div className={styles.heroTag}>Tender Hack · Санкт-Петербург</div>
          <h1 className={styles.heroTitle}>
            Найди лучшую<br />
            <span className={styles.heroAccent}>цену</span> сейчас
          </h1>
          <p className={styles.heroSub}>
            Поиск по Яндекс Маркету, Ozon, Wildberries и открытому Рунету
          </p>
          <SearchBar
            onSearch={handleSearch}
            loading={loading}
            examples={demoMode ? DEMO_HINTS : undefined}
          />
        </section>

        {results && (
          <CorrectionBanner
            original={results.query}
            corrected={results.normalizedQuery}
            variants={results.expandedQueries || []}
            synonyms={{}}
          />
        )}

        {results && !loading && (
          <StatsBar
            results={results}
            activeSource={activeSource}
            onSourceChange={setActiveSource}
          />
        )}

        {error && (
          <div className={styles.error}>
            <span className={styles.errorIcon}>⚠</span>
            {error}
          </div>
        )}

        {(results || loading) && (
          results && !loading && (results.summary?.totalFound || 0) === 0 ? (
            <ErrorState query={results.query} warnings={[]} />
          ) : (
            <ResultsSection
              results={results}
              loading={loading}
              activeSource={activeSource}
            />
          )
        )}

        {!results && !loading && (
          <div className={styles.emptyState}>
            <div className={styles.emptyGrid}>
              {(demoMode ? [] : HINTS).map(hint => (
                <button
                  key={hint}
                  className={styles.hintChip}
                  onClick={() => handleSearch({ query: hint, region: 'Москва' })}
                >
                  {hint}
                </button>
              ))}
            </div>
          </div>
        )}
      </main>

      <footer className={styles.footer}>
        <span>PriceHunt · Tender Hack СПБ 2026</span>
        <span className={styles.footerDot} />
        <span>Портал Поставщиков · ДИТ Москвы</span>
      </footer>
    </div>
  )
}
