import graphene

import projects.schema
import analysis.schema
import recommendations.schema


class Query(projects.schema.Query, graphene.ObjectType):
    hello = graphene.String(default_value="Rewild Your Backyard API")


class Mutation(
    projects.schema.Mutation,
    analysis.schema.Mutation,
    recommendations.schema.Mutation,
    graphene.ObjectType,
):
    pass


schema = graphene.Schema(query=Query, mutation=Mutation)
