import { render } from '@testing-library/react';
import { useRef } from 'react';
import { useRoomAbove } from './useRoomAbove.ts';

function rect(top: number, bottom: number): DOMRect {
  return { top, bottom, left: 0, right: 0, width: 0, height: bottom - top, x: 0, y: top, toJSON: () => ({}) };
}

function Popup({ open, search }: { open: boolean; search: boolean }) {
  const anchor = useRef<HTMLDivElement>(null);
  const popup = useRef<HTMLDivElement>(null);
  useRoomAbove(open, anchor, popup);
  return (
    <div className="map-area" data-testid="area">
      {search && <div className="map-search" data-testid="search" />}
      <div data-testid="anchor" ref={anchor}>
        <div data-testid="popup" ref={popup} />
      </div>
    </div>
  );
}

function stubRects() {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    switch (this.dataset['testid']) {
      case 'area':
        return rect(140, 760);
      case 'search':
        return rect(150, 198);
      case 'anchor':
        return rect(623, 663);
      default:
        return rect(0, 0);
    }
  });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe('useRoomAbove', () => {
  it('gives the popup the room between its button and the bottom of the search box', () => {
    stubRects();
    const { getByTestId } = render(<Popup open search />);
    // 623 (button top) − 8 (gap) − 8 (clearance) − 198 (search box bottom)
    expect(getByTestId('popup').style.getPropertyValue('--room')).toBe('409px');
  });

  it('uses the top of the map when there is no search box', () => {
    stubRects();
    const { getByTestId } = render(<Popup open search={false} />);
    expect(getByTestId('popup').style.getPropertyValue('--room')).toBe('467px');
  });

  it('does nothing while closed', () => {
    stubRects();
    const { getByTestId } = render(<Popup open={false} search />);
    expect(getByTestId('popup').style.getPropertyValue('--room')).toBe('');
  });
});
