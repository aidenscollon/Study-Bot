import type { Profile } from '../../api/types'
import { ClassesSection } from './ClassesSection'
import { DeleteAccountSection } from './DeleteAccountSection'
import { ExamsSection } from './ExamsSection'
import { MaterialsSection } from './MaterialsSection'
import { ProfileSection } from './ProfileSection'

export function ProfilePage({ profile }: { profile: Profile }) {
  return (
    <div className="page">
      <ProfileSection profile={profile} />
      <ClassesSection profile={profile} />
      <ExamsSection profile={profile} />
      <MaterialsSection profile={profile} />
      <DeleteAccountSection profile={profile} />
    </div>
  )
}
