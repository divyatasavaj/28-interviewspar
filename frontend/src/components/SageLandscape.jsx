import {useId} from 'react';

/** Decorative matte landscape; it never represents measured progress or scores. */
export default function SageLandscape({className=''}) {
  const id=useId().replaceAll(':','');
  return <svg className={'sage-landscape '+className} viewBox="0 0 520 200" fill="none" aria-hidden="true" focusable="false">
    <defs>
      <linearGradient id={id+'rear'} x1="100" y1="20" x2="330" y2="200" gradientUnits="userSpaceOnUse"><stop stopColor="var(--tone-blue,#e4ecfb)"/><stop offset="1" stopColor="color-mix(in srgb,var(--tone-blue-ink,#385c97) 54%,var(--tone-lilac,#ece5f5))"/></linearGradient>
      <linearGradient id={id+'front'} x1="200" y1="90" x2="310" y2="210" gradientUnits="userSpaceOnUse"><stop stopColor="var(--tone-coral,#f9ded5)"/><stop offset="1" stopColor="color-mix(in srgb,var(--tone-coral-ink,#894336) 62%,var(--tone-coral,#f9ded5))"/></linearGradient>
      <linearGradient id={id+'stone'} x1="376" y1="12" x2="416" y2="92" gradientUnits="userSpaceOnUse"><stop stopColor="var(--panel)"/><stop offset="1" stopColor="var(--tone-lilac,#ece5f5)"/></linearGradient>
    </defs>
    <ellipse cx="265" cy="179" rx="209" ry="12" fill="var(--sculpture-deep)" opacity=".1"/>
    <path d="M32 176C74 150 104 66 156 69C206 72 221 128 269 117C317 105 316 43 367 40C413 37 458 114 488 176H32Z" fill={'url(#'+id+'rear)'}/>
    <path d="M32 176C74 150 104 66 156 69C206 72 221 128 269 117C317 105 316 43 367 40C413 37 458 114 488 176" stroke="var(--panel)" strokeOpacity=".55" strokeWidth="1.5"/>
    <path d="M30 176C92 183 104 125 148 124C197 123 211 167 257 148C306 128 337 75 375 90C418 108 449 169 490 176H30Z" fill={'url(#'+id+'front)'}/>
    <path d="M30 176C92 183 104 125 148 124C197 123 211 167 257 148C306 128 337 75 375 90C418 108 449 169 490 176" stroke="var(--panel)" strokeOpacity=".45" strokeWidth="1.5"/>
    <path d="M31 176C101 186 137 152 183 155C231 158 248 187 299 174C354 160 404 140 449 158C465 165 478 173 490 176V184H31V176Z" fill="var(--tone-mint,#e3efe9)"/>
    <circle cx="414" cy="43" r="26" fill={'url(#'+id+'stone)'}/>
    <circle cx="414" cy="43" r="25.5" stroke="var(--panel)" strokeOpacity=".7"/>
  </svg>;
}
