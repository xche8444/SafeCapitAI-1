import React, { useState, useEffect } from 'react';

const ASSET_CATEGORY_ORDER = ['Crypto', 'Stock', 'Forex', 'Futures', 'Other'];

const ASSET_CATEGORY_STYLES = {
  Crypto: 'border-yellow-500/30 bg-yellow-500/10 text-yellow-400',
  Stock: 'border-blue-500/30 bg-blue-500/10 text-blue-400',
  Forex: 'border-green-500/30 bg-green-500/10 text-green-400',
  Futures: 'border-purple-500/30 bg-purple-500/10 text-purple-400',
  Other: 'border-border bg-muted/30 text-muted-foreground',
};

const QuestionCard = ({ question, onAnswer, selectedAnswer, disabled = false }) => {
  const [selectedOptions, setSelectedOptions] = useState(
    selectedAnswer ? (Array.isArray(selectedAnswer) ? selectedAnswer : [selectedAnswer]) : []
  );
  const [expandedCategories, setExpandedCategories] = useState({});

  useEffect(() => {
    if (selectedAnswer) {
      setSelectedOptions(Array.isArray(selectedAnswer) ? selectedAnswer : [selectedAnswer]);
    } else {
      setSelectedOptions([]);
    }
  }, [question.id, selectedAnswer]);

  useEffect(() => {
    if (question.id !== 10) return;

    const nextExpanded = {};
    question.options.forEach((option) => {
      if (!selectedOptions.includes(option)) return;
      const asset = parseAssetOption(option);
      nextExpanded[asset.category] = true;
    });
    setExpandedCategories(prev => ({
      ...prev,
      ...nextExpanded,
    }));
  }, [question.id, question.options, selectedOptions]);

  const handleOptionClick = (option) => {
    if (disabled) return;

    if (question.multiple) {
      let newSelection;

      if (selectedOptions.includes(option)) {
        newSelection = selectedOptions.filter(item => item !== option);
      } else {
        if (question.maxSelections && selectedOptions.length >= question.maxSelections) {
          return;
        }
        newSelection = [...selectedOptions, option];
      }

      setSelectedOptions(newSelection);
      onAnswer(question.id, newSelection);
    } else {
      setSelectedOptions([option]);
      onAnswer(question.id, option);
    }
  };

  const isOptionSelected = (option) => selectedOptions.includes(option);

  const isOptionDisabled = (option) => {
    if (disabled) return true;
    if (!question.multiple || !question.maxSelections) return false;
    return !isOptionSelected(option) && selectedOptions.length >= question.maxSelections;
  };

  const getMultipleHint = () => {
    if (question.maxSelections && question.minSelections) {
      if (question.maxSelections === question.minSelections) {
        return `Select exactly ${question.maxSelections}`;
      }
      return `Select ${question.minSelections} to ${question.maxSelections}`;
    }
    if (question.maxSelections) return `Select up to ${question.maxSelections}`;
    if (question.minSelections) return `Select at least ${question.minSelections}`;
    return 'Select all that apply';
  };

  const getSelectionStatus = () => {
    if (!question.multiple || question.id !== 10) return null;

    const current = selectedOptions.length;
    const min = question.minSelections || 0;
    const max = question.maxSelections || Infinity;

    if (current < min) {
      return <span className="inline-block text-xs font-medium px-2 py-1 rounded bg-orange-500/10 border border-orange-500/30 text-orange-500 mt-2">Please select at least {min}</span>;
    }
    if (current > max) {
      return <span className="inline-block text-xs font-medium px-2 py-1 rounded bg-destructive/10 border border-destructive/30 text-destructive mt-2">Please select no more than {max}</span>;
    }
    return <span className="inline-block text-xs font-medium px-2 py-1 rounded bg-green-500/10 border border-green-500/30 text-green-500 mt-2">Selected {current} of {max}</span>;
  };

  const parseAssetOption = (option) => {
    if (typeof option !== 'string') {
      return {
        value: option,
        name: String(option),
        symbol: '',
        category: 'Other',
      };
    }

    const [assetPart, categoryPart] = option.split(' - ');
    const match = assetPart.match(/^(.*)\s+\(([^)]+)\)$/);

    return {
      value: option,
      name: match ? match[1].trim() : assetPart.trim(),
      symbol: match ? match[2].trim() : '',
      category: (categoryPart || 'Other').trim(),
    };
  };

  const getAssetGroups = () => {
    const groups = question.options.reduce((acc, option) => {
      const asset = parseAssetOption(option);
      if (!acc[asset.category]) acc[asset.category] = [];
      acc[asset.category].push(asset);
      return acc;
    }, {});

    return ASSET_CATEGORY_ORDER
      .filter(category => groups[category]?.length)
      .map(category => ({ category, assets: groups[category] }));
  };

  const toggleCategory = (category) => {
    setExpandedCategories(prev => ({
      ...prev,
      [category]: !prev[category],
    }));
  };

  const renderAssetPreferences = () => {
    const groups = getAssetGroups();

    return (
      <div className={`flex flex-col gap-4 ${disabled ? 'pointer-events-none' : ''}`}>
        {groups.map(({ category, assets }) => (
          <section
            key={category}
            className="min-w-0 rounded-xl border border-border bg-background/35 overflow-hidden"
          >
            <button
              type="button"
              onClick={() => toggleCategory(category)}
              className={`w-full px-4 py-3 border-b text-left text-sm font-semibold transition-colors hover:bg-muted/30 ${ASSET_CATEGORY_STYLES[category] || ASSET_CATEGORY_STYLES.Other}`}
            >
              <div className="flex items-center justify-between gap-3">
                <span>{category}</span>
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-background/50 px-2 py-0.5 text-xs font-medium text-muted-foreground">
                    {assets.filter(asset => isOptionSelected(asset.value)).length}/{assets.length}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {expandedCategories[category] ? 'Collapse' : 'Expand'}
                  </span>
                </div>
              </div>
            </button>

            {expandedCategories[category] && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 p-3">
              {assets.map((asset) => {
                const selected = isOptionSelected(asset.value);
                const optionDisabled = isOptionDisabled(asset.value);
                const tooltipText = asset.symbol ? `${asset.name} (${asset.symbol})` : asset.name;

                return (
                  <button
                    key={asset.value}
                    type="button"
                    onClick={() => !optionDisabled && handleOptionClick(asset.value)}
                    disabled={optionDisabled}
                    className={`group relative min-h-[52px] rounded-lg border px-3 py-2 text-left transition-all duration-200 ${
                      selected
                        ? 'border-primary bg-primary/15 shadow-sm'
                        : 'border-border bg-card/50 hover:border-primary/40 hover:bg-card'
                    } ${optionDisabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="min-w-0 flex items-center gap-3">
                        <div className="truncate text-sm font-medium text-foreground">
                          {asset.name}
                        </div>
                        {asset.symbol && (
                          <div className="shrink-0 rounded-md bg-muted px-2 py-1 font-mono text-xs text-muted-foreground">
                            {asset.symbol}
                          </div>
                        )}
                      </div>
                      {selected && (
                        <span className="shrink-0 rounded-md bg-primary/20 px-2 py-1 text-xs font-semibold text-primary">
                          Selected
                        </span>
                      )}
                    </div>
                    <div className="pointer-events-none absolute bottom-full left-3 right-3 z-30 mb-2 rounded-lg border border-border bg-card px-3 py-2 text-xs font-medium text-foreground opacity-0 shadow-xl transition-opacity duration-150 group-hover:opacity-100">
                      {tooltipText}
                    </div>
                  </button>
                );
              })}
            </div>
            )}
          </section>
        ))}
      </div>
    );
  };

  const renderStandardOptions = () => (
    <div className={`flex flex-col gap-3 ${disabled ? 'pointer-events-none' : ''}`}>
      {question.options.map((option, index) => {
        const selected = isOptionSelected(option);
        const optionDisabled = isOptionDisabled(option);

        return (
          <div
            key={index}
            className={`flex items-center px-5 py-3.5 rounded-xl cursor-pointer transition-all duration-300 border relative overflow-hidden ${
              selected
                ? 'bg-primary/15 border-primary shadow-lg shadow-primary/20'
                : 'bg-background/30 border-border hover:bg-background/80 hover:border-primary/30 hover:translate-x-1'
            } ${optionDisabled ? 'opacity-50 cursor-not-allowed bg-background/20' : ''}`}
            onClick={() => !optionDisabled && handleOptionClick(option)}
          >
            <div className="mr-3.5 flex-shrink-0">
              {question.multiple ? (
                <div className={`w-[18px] h-[18px] border-2 rounded flex items-center justify-center transition-all duration-300 ${
                  selected
                    ? 'bg-primary border-primary'
                    : optionDisabled
                      ? 'border-border/50 bg-background/50'
                      : 'border-muted-foreground/30'
                }`}>
                  {selected && (
                    <div className="h-2 w-2 rounded-sm bg-primary-foreground" />
                  )}
                </div>
              ) : (
                <div className={`w-[18px] h-[18px] border-2 rounded-full flex items-center justify-center transition-all duration-300 ${
                  selected ? 'border-primary' : 'border-muted-foreground/30'
                }`}>
                  {selected && (
                    <div className="w-2 h-2 bg-primary rounded-full animate-[radioDotAppear_0.3s_ease]" />
                  )}
                </div>
              )}
            </div>
            <span className={`text-sm leading-snug flex-1 ${
              selected ? 'text-foreground font-medium' : optionDisabled ? 'text-muted-foreground' : 'text-foreground'
            }`}>
              {option}
            </span>
          </div>
        );
      })}
    </div>
  );

  return (
    <div className={`bg-card/50 backdrop-blur-md border border-border rounded-2xl p-6 shadow-xl transition-all duration-300 hover:-translate-y-0.5 hover:shadow-2xl ${disabled ? 'opacity-80 pointer-events-none' : ''}`}>
      <div className="mb-6">
        <h2 className="text-foreground text-lg font-semibold leading-relaxed mb-2">{question.question}</h2>
        {question.multiple && (
          <p className="text-primary text-sm font-medium mb-2">{getMultipleHint()}</p>
        )}
        {getSelectionStatus()}
      </div>

      {question.id === 10 ? renderAssetPreferences() : renderStandardOptions()}
    </div>
  );
};

export default QuestionCard;
