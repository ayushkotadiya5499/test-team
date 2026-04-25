"""API endpoints for team management."""
from fastapi import APIRouter, Depends, Query
from typing import Optional, List

from src.core.database import get_db
from app.teams.schemas.team import (
    TeamCreate,
    TeamUpdate,
    TeamResponse,
    TeamDetailResponse,
    TeamListResponse,
    TeamMemberResponse,
    TeamUserAdd,
    TeamUserAddResponse,
)
from app.core.auth import verify_admin_user
from app.teams.services.team_service import TeamService
from app.teams.services.team_user_service import TeamUserService
from typing import Annotated

router = APIRouter(prefix="/teams", tags=["teams"])


# ============ Team CRUD ============

@router.post("", response_model=TeamResponse, status_code=201)
async def create_team(
    team_data: TeamCreate,
    service: Annotated[TeamService, Depends()],
    admin_email: Annotated[str, Depends(verify_admin_user)],
) -> TeamResponse:
    """
    Create a new team.
    Requires admin authentication.

    team_type must be 'tech' (React, Node, Python) or 'project'.
    """
    team = await service.create_team(team_data)
    return TeamResponse.model_validate(team)


@router.get("", response_model=TeamListResponse)
async def list_teams(
    team_service: Annotated[TeamService, Depends()],
    team_user_service: Annotated[TeamUserService, Depends()],
    admin_email: Annotated[str, Depends(verify_admin_user)],
    team_type: Optional[str] = Query(None, regex="^(tech|project)$"),
    is_active: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
) -> TeamListResponse:
    """
    List all teams with member counts.
    Requires admin authentication.
    """
    teams, total = await team_service.list_teams(
        team_type=team_type, is_active=is_active, page=page, page_size=page_size
    )

    response_teams = []
    for team in teams:
        member_count = await team_user_service.get_team_member_count(team.id)
        response_teams.append(TeamResponse(
            id=team.id,
            name=team.name,
            team_type=team.team_type,
            description=team.description,
            gitlab_group_path=team.gitlab_group_path,
            is_active=team.is_active,
            member_count=member_count,
            created_at=team.created_at,
            updated_at=team.updated_at,
        ))

    return TeamListResponse(total=total, teams=response_teams)


@router.get("/{team_id}", response_model=TeamDetailResponse)
async def get_team(
    team_id: int,
    service: Annotated[TeamService, Depends()],
    admin_email: Annotated[str, Depends(verify_admin_user)],
) -> TeamDetailResponse:
    """
    Get team details with all members.
    Requires admin authentication.
    """
    team = await service.get_team_by_id(team_id)

    members = [
        TeamMemberResponse(
            id=tm.user.id,
            email=tm.user.email,
            display_name=tm.user.display_name,
            role=tm.user.role,
            is_active=tm.user.is_active,
        )
        for tm in team.members if tm.user
    ]

    return TeamDetailResponse(
        id=team.id,
        name=team.name,
        team_type=team.team_type,
        description=team.description,
        gitlab_group_path=team.gitlab_group_path,
        is_active=team.is_active,
        members=members,
        created_at=team.created_at,
        updated_at=team.updated_at,
    )


@router.put("/{team_id}", response_model=TeamResponse)
async def update_team(
    team_id: int,
    update_data: TeamUpdate,
    service: Annotated[TeamService, Depends()],
    team_user_service: Annotated[TeamUserService, Depends()],
    admin: str = Depends(verify_admin_user),
) -> TeamResponse:
    """
    Update a team.
    Requires admin authentication.
    """
    team = await service.update_team(team_id, update_data)
    member_count = await team_user_service.get_team_member_count(team_id)

    return TeamResponse(
        id=team.id,
        name=team.name,
        team_type=team.team_type,
        description=team.description,
        gitlab_group_path=team.gitlab_group_path,
        is_active=team.is_active,
        member_count=member_count,
        created_at=team.created_at,
        updated_at=team.updated_at,
    )


@router.delete("/{team_id}")
async def delete_team(
    team_id: int,
    service: Annotated[TeamService, Depends()],
    admin: str = Depends(verify_admin_user),
):
    """
    Delete a team (soft delete by setting is_active=False).
    Requires admin authentication.
    """
    team = await service.delete_team(team_id)
    return {"message": f"Team '{team.name}' deactivated successfully"}


# ============ Team Membership ============

@router.post("/{team_id}/users", response_model=TeamUserAddResponse)
async def add_users_to_team(
    team_id: int,
    user_data: TeamUserAdd,
    team_user_service: Annotated[TeamUserService, Depends()],
    admin: str = Depends(verify_admin_user),
) -> TeamUserAddResponse:
    """
    Add users to a team.
    Requires admin authentication.
    """
    added, already_members, not_found = await team_user_service.add_users_to_team(
        team_id, user_data.user_ids
    )

    return TeamUserAddResponse(
        added=added,
        already_members=already_members,
        not_found=not_found,
        message=f"Added {added} users to team"
    )


@router.delete("/{team_id}/users/{user_id}")
async def remove_user_from_team(
    team_id: int,
    user_id: int,
    team_user_service: Annotated[TeamUserService, Depends()],
    admin: str = Depends(verify_admin_user),
):
    """
    Remove a user from a team.
    Requires admin authentication.
    """
    await team_user_service.remove_user_from_team(team_id, user_id)
    return {"message": "User removed from team successfully"}


@router.get("/{team_id}/users", response_model=List[TeamMemberResponse])
async def list_team_members(
    team_id: int,
    team_user_service: Annotated[TeamUserService, Depends()],
    admin: str = Depends(verify_admin_user),
) -> List[TeamMemberResponse]:
    """
    List all members of a team.
    Requires admin authentication.
    """
    users = await team_user_service.get_team_members(team_id)

    return [
        TeamMemberResponse(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            role=user.role,
            is_active=user.is_active,
        )
        for user in users
    ]
