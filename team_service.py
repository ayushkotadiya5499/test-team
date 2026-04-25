"""Team service - Business logic for team management."""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from sqlalchemy.orm import selectinload
from typing import Optional, List
from loguru import logger

from app.teams.models.team import Team, TeamUser
from app.teams.schemas.team import TeamCreate, TeamUpdate
from src.core.database import get_db
from fastapi import Depends


class TeamService:
    """Service for team management business logic."""

    def __init__(self, session: AsyncSession = Depends(get_db)):
        self.session = session

    async def check_duplicate_team(self, name: str, team_type: str) -> bool:
        """
        Check if a team with the same name and type already exists.

        Args:
            db: Database session
            name: Team name
            team_type: Team type ('tech' or 'project')

        Returns:
            True if duplicate exists, False otherwise

        Raises:
            ValueError: If duplicate team exists
        """
        existing = await self.session.execute(
            select(Team).where(
                and_(
                    func.lower(Team.name) == name.lower(),
                    Team.team_type == team_type
                )
            )
        )
        if existing.scalar_one_or_none():
            raise ValueError(f"Team '{name}' of type '{team_type}' already exists")
        return False

    async def create_team(self, team_data: TeamCreate) -> Team:
        """
        Create a new team in the database.

        Args:
            team_data: Team creation data (TeamCreate schema)

        Returns:
            Created Team object

        Raises:
            ValueError: If team with same name and type already exists
        """
        try:
            await self.check_duplicate_team(team_data.name, team_data.team_type)

            team = Team(
                name=team_data.name,
                team_type=team_data.team_type,
                description=team_data.description,
                gitlab_group_path=team_data.gitlab_group_path,
            )
            self.session.add(team)
            await self.session.commit()
            await self.session.refresh(team)

            logger.info(f"Created team: {team.name} ({team.team_type})")
            return team
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error creating team: {e}")
            raise

    async def list_teams(
        self,
        team_type: Optional[str] = None,
        is_active: bool = True,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[List[Team], int]:
        """
        List all teams with member counts and pagination.

        Args:
            db: Database session
            team_type: Filter by team type ('tech', 'project', or None for all)
            is_active: Filter by active status (default: True)
            page: Page number (1-indexed)
            page_size: Number of items per page

        Returns:
            Tuple of (list of teams, total count)
        """
        try:
            member_count_subq = (
                select(
                    TeamUser.team_id,
                    func.count(TeamUser.id).label("member_count")
                )
                .group_by(TeamUser.team_id)
                .subquery()
            )

            query = (
                select(Team, func.coalesce(member_count_subq.c.member_count, 0).label("member_count"))
                .outerjoin(member_count_subq, Team.id == member_count_subq.c.team_id)
                .where(Team.is_active == is_active)
            )

            if team_type:
                query = query.where(Team.team_type == team_type)

            count_query = select(func.count(Team.id)).where(Team.is_active == is_active)
            if team_type:
                count_query = count_query.where(Team.team_type == team_type)
            total = (await self.session.execute(count_query)).scalar() or 0

            offset = (page - 1) * page_size
            query = query.offset(offset).limit(page_size).order_by(Team.team_type, Team.name)

            result = await self.session.execute(query)
            rows = result.all()

            teams = [team for team, _ in rows]
            return teams, total
        except Exception as e:
            logger.error(f"Error listing teams: {e}")
            raise

    async def get_team_by_id(self, team_id: int) -> Team:
        """
        Get a single team with all its members.

        Args:
            db: Database session
            team_id: Team ID

        Returns:
            Team object with members loaded

        Raises:
            ValueError: If team not found
        """
        try:
            result = await self.session.execute(
                select(Team)
                .where(Team.id == team_id)
                .options(selectinload(Team.members).selectinload(TeamUser.user))
            )
            team = result.scalar_one_or_none()

            if not team:
                raise ValueError(f"Team with id {team_id} not found")

            return team
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error getting team {team_id}: {e}")
            raise

    async def update_team(self, team_id: int, update_data: TeamUpdate) -> Team:
        """
        Update a team's information.

        Args:
            team_id: Team ID
            update_data: Data to update (TeamUpdate schema)

        Returns:
            Updated Team object

        Raises:
            ValueError: If team not found
        """
        try:
            result = await self.session.execute(select(Team).where(Team.id == team_id))
            team = result.scalar_one_or_none()

            if not team:
                raise ValueError(f"Team with id {team_id} not found")

            if update_data.name is not None:
                team.name = update_data.name.strip()
            if update_data.description is not None:
                team.description = update_data.description
            if update_data.gitlab_group_path is not None:
                team.gitlab_group_path = update_data.gitlab_group_path
            if update_data.is_active is not None:
                team.is_active = update_data.is_active

            await self.session.commit()
            await self.session.refresh(team)

            logger.info(f"Updated team: {team.name}")
            return team
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error updating team {team_id}: {e}")
            raise

    async def delete_team(self, team_id: int) -> Team:
        """
        Delete (soft delete) a team by setting is_active=False.

        Args:
            db: Database session
            team_id: Team ID

        Returns:
            Updated Team object

        Raises:
            ValueError: If team not found
        """
        try:
            result = await self.session.execute(select(Team).where(Team.id == team_id))
            team = result.scalar_one_or_none()

            if not team:
                raise ValueError(f"Team with id {team_id} not found")

            team.is_active = False
            await self.session.commit()

            logger.info(f"Deleted (deactivated) team: {team.name}")
            return team
        except ValueError:
            raise
        except Exception as e:
            logger.error(f"Error deleting team {team_id}: {e}")
            raise
