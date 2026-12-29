import type { BoardCell, GameView } from '../types';

interface Props {
  state: GameView;
  onGuess: (word: string) => void;
}

const COLOR_LABEL: Record<string, string> = {
  red: 'Червоні',
  blue: 'Сині',
  police: 'Поліцейський',
  grey: 'Нейтральна',
};

function cellClass(cell: BoardCell, isMasterView: boolean): string {
  if (cell.revealed_color) return `cell revealed color-${cell.revealed_color}`;
  if (isMasterView && cell.color) return `cell master-hint master-${cell.color}`;
  return 'cell hidden';
}

export function BoardGrid({ state, onGuess }: Props) {
  return (
    <div className="board-wrap">
      <div className="board" role="grid" aria-label="Ігрове поле 5×5">
        {state.board.map((cell) => {
          const canClick = state.can.guess && !cell.revealed_color;
          return (
            <button
              key={cell.index}
              type="button"
              className={cellClass(cell, state.is_master_view)}
              disabled={!canClick}
              onClick={() => onGuess(cell.word)}
              title={
                cell.revealed_color
                  ? `${COLOR_LABEL[cell.revealed_color]} — відкрита`
                  : state.is_master_view && cell.color
                    ? `Майстер бачить: ${COLOR_LABEL[cell.color]}`
                    : 'Невідкрита карта'
              }
            >
              <span className="word">{cell.word}</span>
              {cell.revealed_color && <span className="reveal-tag">{COLOR_LABEL[cell.revealed_color]}</span>}
              {!cell.revealed_color && state.is_master_view && cell.color &&
                (cell.color === 'police' ? (
                  <span className="master-police-icon" role="img" aria-label="Поліцейський">
                    ⚠
                  </span>
                ) : (
                  <span className={`master-dot dot-${cell.color}`} />
                ))}
            </button>
          );
        })}
      </div>
      <p className="hint">
        {state.is_master_view
          ? 'Ви майстер: кольори невідкритих карт бачите лише ви (крапка у куті; поліцейський — заштрихована карта з ⚠). Гравці — ні.'
          : 'Ви гравець: кольори невідкритих карт приховані сервером.'}
      </p>
    </div>
  );
}
