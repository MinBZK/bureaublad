"use client";
import { useRef, useState } from "react";
import { AutoComplete, Input, Tag } from "antd";
import { SearchOutlined } from "@ant-design/icons";
import api from "@/lib/axios";
import { useTranslations } from "../../../../i18n/TranslationsProvider";

const DEBOUNCE_MS = 300;

function SearchBar({ serviceTitles = {} }) {
  const tSearch = useTranslations("Search");
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState([]);
  const resultsRef = useRef(new Map());
  const timerRef = useRef(null);
  const requestSeqRef = useRef(0);

  const handleSearch = (value) => {
    setQuery(value);
    if (timerRef.current) clearTimeout(timerRef.current);

    const q = value.trim();
    if (!q) {
      setOptions([]);
      return;
    }

    timerRef.current = setTimeout(async () => {
      const seq = ++requestSeqRef.current;
      try {
        const res = await api.get("/search", { params: { q } });
        // Ignore responses that arrive after the field was cleared or a
        // result was selected.
        if (seq !== requestSeqRef.current) return;
        const results = res?.data?.results ?? [];
        resultsRef.current = new Map(
          results.map((result) => [`${result.service}:${result.id}`, result]),
        );
        setOptions(
          results.map((result) => ({
            value: `${result.service}:${result.id}`,
            disabled: !result.url,
            label: (
              <div className="rh-search-result">
                <span className="rh-search-result-title">{result.title}</span>
                <span className="rh-search-result-meta">
                  <Tag>{serviceTitles[result.service] ?? result.service}</Tag>
                  {result.path && (
                    <span className="rh-search-result-path">{result.path}</span>
                  )}
                </span>
              </div>
            ),
          })),
        );
      } catch {
        if (seq !== requestSeqRef.current) return;
        setOptions([]);
      }
    }, DEBOUNCE_MS);
  };

  const handleChange = (value) => {
    setQuery(value);
    if (!value.trim()) {
      if (timerRef.current) clearTimeout(timerRef.current);
      requestSeqRef.current += 1;
      setOptions([]);
    }
  };

  const handleSelect = (value) => {
    const result = resultsRef.current.get(value);
    // Reset the field: the option value is an internal service:id key, not
    // something to show. The result opens in a new tab instead.
    if (timerRef.current) clearTimeout(timerRef.current);
    requestSeqRef.current += 1;
    setQuery("");
    setOptions([]);
    if (result?.url) {
      window.open(result.url, "_blank", "noopener,noreferrer");
    }
  };

  return (
    <AutoComplete
      className="rh-search-autocomplete"
      value={query}
      options={options}
      onSearch={handleSearch}
      onChange={handleChange}
      onSelect={handleSelect}
    >
      <Input
        allowClear
        prefix={<SearchOutlined />}
        placeholder={tSearch("placeholder")}
        aria-label={tSearch("placeholder")}
      />
    </AutoComplete>
  );
}

export default SearchBar;
