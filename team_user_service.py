"""Team user service - Business logic for team membership management."""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from typing import List, Tuple
from loguru import logger

from app.teams.models.team import Team, TeamUser
from app.users.models.user import User
from fastapi import Depends
from src.core.database import get_db


class TeamUserService:
    """Service for team membership management business logic."""

    def __init__(self, session: AsyncSession = Depends(get_db)):
        self.session = session

    async def get_team_member_count(self, team_id: int) -> int:
        """
        Get the count of members in a team.

        Args:
            db: Database session
            team_id: Team ID

        Returns:
            Number of users in the team
        """
        try:
            result = await self.session.execute(
                select(func.count(TeamUser.id)).where(TeamUser.team_id == team_id)
            )
            return result.scalar() or 0
        except Exception as e:
            logger.error(f"Error getting team member count: {e}")
            raise

    async def add_users_to_team(
        self,
        team_id: int,
        user_ids: List[int]
    ) -> Tuple[int, int, int]:
        """
        Add multiple users to a team.

        Args:
            db: Database session
            team_id: Team ID
            user_ids: List of user IDs to add

        Returns:
            Tuple of (added, already_members, not_found)

        Raises:
            ValueError: If team not found
        """
        try:
            team_result = await self.session.execute(select(Team).where(Team.id == team_id))
            team = team_result.scalar_one_or_none()
            if not team:
                raise ValueError(f"Team with id {team_id} not found")

            added = 0
            already_members = 0
            not_found = 0

            for user_id in user_ids:
                user_result = await self.session.execute(select(User).where(User.id == user_id))
                user = user_result.scalar_one_or_none()

                if not user:
                    not_found += 1
                    continue

                existing = await self.session.execute(
                    select(TeamUser).where(
                        and_(TeamUser.team_id == team_id, TeamUser.user_id == user_id)
                    )
                )
                if existing.scalar_one_or_none():
                    already_members += 1
                    continue

                team_user = TeamUser(team_id=team_id, user_id=user_id)
                self.session.add(team_user)
                added += 1

            await self.session.commit()

            logger.info(f"Added {added} users to team '{team.name}'")

            return added, already_members, not_found
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error adding users to team: {e}")
            raise

    async def remove_user_from_team(self, team_id: int, user_id: int) -> None:
        """
        Remove a user from a team.

        Args:
            db: Database session
            team_id: Team ID
            user_id: User ID

        Raises:
            ValueError: If user is not a member of the team
        """
        try:
            result = await self.session.execute(
                select(TeamUser).where(
                    and_(TeamUser.team_id == team_id, TeamUser.user_id == user_id)
                )
            )
            team_user = result.scalar_one_or_none()

            if not team_user:
                raise ValueError(f"User {user_id} is not a member of team {team_id}")

            await self.session.delete(team_user)
            await self.session.commit()

            logger.info(f"Removed user {user_id} from team {team_id}")
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error removing user from team: {e}")
            raise

    async def get_team_members(self, team_id: int) -> List[User]:
        """
        Get all members of a team.

        Args:
            db: Database session
            team_id: Team ID

        Returns:
            List of User objects that are members of the team

        Raises:
            ValueError: If team not found
        """
        try:
            team_result = await self.session.execute(select(Team).where(Team.id == team_id))
            if not team_result.scalar_one_or_none():
                raise ValueError(f"Team with id {team_id} not found")

            result = await self.session.execute(
                select(User)
                .join(TeamUser, TeamUser.user_id == User.id)
                .where(TeamUser.team_id == team_id)
                .order_by(User.display_name)
            )
            return list(result.scalars().all())
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error getting team members: {e}")
            raise
